"""Work order 127 (issues #3, #12, #6, #16, #79): cells the route keeps out of, and the owner's gate decisions of 2026-12-22. Core tests: boards and cells of fixtures/wo127 (no HUD), the fixtures
of work orders 44 and 90, the tracked answer catalogue. No device, no recordings (the replay of the recorded cases is test_wo127_replay.py).

Every newly accepted case has its negative tests here:
  no-entry sign in its brighter phase (marks.find_noentry)   NoEntryReader
  a rune under the sign reaches the solver (spin.sh too)      NoEntryRule (the answer for the colour, NO_SOLVABLE in every batch; FIRST_WAVE_NO alone is refused)
  locked runes: limit 0                                       LockRule
  sticky cells (--sticky, or an answered look)                StickyReader, StickyPlanning, StickyGate, StickyAnswers
  shocked cells in the fast loop                              TurnShock
  a glass rune under GO or END, the spark on a red rune       Glass
  a no-entry sign over a 淨化印記 rune                          SignTest
Round 2 (review 127): the sticky defender by its name (Medium 1)   StickyDefender; the Low rows that were closed   Round2
Issue #110: a second mark beside the sticky icon   StickyDefender; the capture before the touch, through both tools to the touch-down on the fake phone   SendGuards
"""
import contextlib
import io
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone' / 'tools'))
import drag
import fake_device
import marks
import special_cells
import spin_one
import turn
from turn import Stop

import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

FX = HERE / 'fixtures' / 'wo127'
ORDINARY, DO_NOT_TOUCH, MOVABLE = 'normal (no special rule)', 'do not touch', 'may be moved, does not dissolve'
P2A = [(2, 0), (5, 0), (0, 2), (4, 2), (5, 2), (2, 4), (3, 4)]   # the seven Water runes of p2a: all under the sign, 5,2 in the brighter phase
P2B = [(4, 0), (5, 0), (1, 1), (1, 2), (2, 2), (5, 2), (5, 3), (1, 4), (2, 4), (3, 4)]


def frame(name, folder=FX):
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = cv2.imread(str(folder / f'{name}-board.png'))
    return out


def old(name):
    """A board of work order 44 (fixtures/marks): r-u1 = 8 Water runes under the sign, v2 = 8 locked Wood."""
    return frame(name, HERE / 'fixtures' / 'marks')


def put(dst, src, cell, src_cell):
    (x, y), (sx, sy) = cell, src_cell
    dst[620 + 90 * y:710 + 90 * y, 90 * x:90 * x + 90] = src[620 + 90 * sy:710 + 90 * sy, 90 * sx:90 * sx + 90]


def plan_of(f, extra=()):
    marked = turn.mark_info(f)
    log = Path(tempfile.mkdtemp()) / 'plan.log'
    path, labels = turn.dry(f, ['--max-path=16', '--beam=300', *extra, *marked['flags']], 60, log)
    return marked, path, labels, log.read_text(encoding='utf-8-sig')


def gate(f, text, route, **kw):
    ref = Path(tempfile.mkdtemp()) / 'ref.png'
    cv2.imwrite(str(ref), f)
    pre = special_cells.PreTouch(ref, route=route, plan_text=text, **kw)
    pre.preflight()
    pre.veto(f)
    return pre


class Rules:
    """A stand-in for known_states.KnownStates with the answers of a test: {(type, state): handling}."""
    def __init__(self, answers):
        self.by_state = {(base, (state,)): {handling} if isinstance(handling, str) else set(handling) for (base, state), handling in answers.items()}
        self.conflicts = set()

    def lookup(self, base, state):
        import known_states
        given = self.by_state.get((base, (state,)), set())
        if len(given) != 1:
            return known_states.Rule(reason='no user answer for this base and state set')
        return known_states.Rule(None, base, (state,), next(iter(given)), '')

    def exemplars(self, state):
        return []

    def kind_handling(self, state):
        given = set().union(*(h for k, h in self.by_state.items() if k[1] == (state,)), set())
        if not given:
            return None, f'no user answer for the state {state}'
        if len(given) != 1:
            return None, f'the user answers for the state {state} give different handling: {sorted(given)}'
        return next(iter(given)), ''


class NoEntryReader(unittest.TestCase):
    def test_the_rune_in_the_brighter_phase_counts_when_every_other_rune_of_the_colour_carries_the_sign(self):
        for name, cells, weak in (('slash-p2a', P2A, (5, 2)), ('slash-p2b', P2B, (5, 3))):
            f = frame(name)
            self.assertEqual(marks.find_noentry(f), {c: 'Water' for c in cells}, name)
            self.assertEqual(list(marks.noentry_weak(f)), [weak], name)
            self.assertLess(marks.noentry_scores(f)[weak[1], weak[0]], marks.NOENTRY_MIN)
            self.assertGreaterEqual(marks.noentry_scores(f)[weak[1], weak[0]], marks.NOENTRY_WEAK)

    def test_a_plain_rune_of_the_colour_on_the_board_keeps_the_weak_cell_unread(self):
        f = frame('slash-p2a')
        put(f, frame('glass-cd399'), (1, 0), (1, 0))   # a plain Water rune without a sign
        self.assertEqual(marks.base_colour(f, 1, 0), 'Water')
        self.assertNotIn((5, 2), marks.find_noentry(f))
        with self.assertRaisesRegex(Stop, 'no_entry_sign_on_some_runes_only'):
            turn.mark_info(f)

    def test_two_weak_cells_and_a_weaker_sign_stay_unread(self):
        f = frame('slash-p2a')
        put(f, f, (2, 0), (5, 2))   # a second rune in the brighter phase
        self.assertEqual(sorted(marks.find_noentry(f)), sorted(c for c in P2A if c not in ((2, 0), (5, 2))))
        g = frame('slash-p2a')
        cell = g[620 + 180:620 + 270, 450:540]
        cell[:] = cv2.medianBlur(cell, 31)   # the ring and the bar of the sign are gone, the dim look stays: below NOENTRY_WEAK
        self.assertLess(marks.noentry_scores(g)[2, 5], marks.NOENTRY_WEAK)
        self.assertNotIn((5, 2), marks.find_noentry(g))

    def test_too_few_strong_signs_give_no_context(self):
        with patch.object(marks, 'NOENTRY_WEAK_CONTEXT', 7):
            self.assertNotIn((5, 2), marks.find_noentry(frame('slash-p2a')))

    def test_boards_without_a_weak_cell_read_as_before(self):
        self.assertEqual(marks.noentry_weak(old('r-u1')), {})
        self.assertEqual(len(marks.find_noentry(old('r-u1'))), 8)
        for name in ('v2', 'b-now'):
            self.assertEqual(marks.find_noentry(old(name)), {}, name)
        for name in ('sticky-b4w5', 'sticky-relic', 'glass-cd399', 'shocked-a15b1w3-gate'):
            self.assertEqual(marks.find_noentry(frame(name)), {}, name)


class NoEntryRule(unittest.TestCase):
    """Issue #6 and owner decision 1 of 2026-12-22."""
    def test_the_answer_covers_only_its_colour_and_its_handling(self):
        rules = Rules({('water', 'no_solvable'): MOVABLE, ('fire', 'no_solvable'): ORDINARY})
        self.assertEqual(special_cells.noentry_answered('Water', rules=rules), (True, ''))
        ok, why = special_cells.noentry_answered('Light', rules=rules)
        self.assertFalse(ok)
        self.assertRegex(why, r'colour light.*cover: fire, water')
        ok, why = special_cells.noentry_answered('Fire', rules=rules)
        self.assertFalse(ok)
        self.assertIn('this check only knows', why)

    def test_the_tracked_answer_of_the_user_names_water(self):  # noqa: D102
        import known_states
        rules = known_states.KnownStates(Path(tempfile.mkdtemp()) / 'review', public=ROOT / 'phone' / 'datasets' / 'labelled', provisional=None)   # the tracked catalogue alone
        self.assertEqual(special_cells.noentry_answered('Water', rules=rules), (True, ''))
        for colour in ('Light', 'Fire', 'Wood', 'Dark', 'Heart'):
            self.assertFalse(special_cells.noentry_answered(colour, rules=rules)[0], colour)
        self.assertFalse(special_cells.noentry_answered('Water', rules=known_states.KnownStates(Path(tempfile.mkdtemp()) / 'review', provisional=None))[0])   # no store, no answer

    def test_without_the_answer_the_planning_stops_by_name(self):
        with patch.object(special_cells, 'noentry_answered', lambda colour, *a, **k: (False, 'no user answer')):
            with self.assertRaisesRegex(Stop, r'no_solvable_answer_missing:.*a Water rune under a no-entry sign'):
                turn.mark_info(frame('slash-p2a'))

    def test_the_slashed_board_is_planned_with_the_colour_blocked_in_every_batch(self):
        with patch.object(special_cells, 'noentry_answered', lambda colour, *a, **k: (colour == 'Water', 'no answer')):
            for name, cells in (('slash-p2a', P2A), ('slash-p2b', P2B)):
                marked, path, labels, text = plan_of(frame(name))
                self.assertEqual((marked['blocked'], sorted(marked['exempt'])), (['Water'], sorted(cells)), name)
                self.assertIn('--no-solvable=w', marked['flags'])
                self.assertTrue(any('brighter phase' in note for note in marked['notes']), name)
                self.assertRegex(text, r'NO_SOLVABLE_RESULT=Water:0 ok')
                turn.check_marked_plan(marked, path, labels, text, {})
                self.assertTrue(all(labels[y * 6 + x] == 'Water' for x, y in cells))
                gate(frame(name), text, path)   # the gate of the send accepts the same plan on the same board

    def test_spin_sh_passes_the_sign_to_the_solver_as_turn_py_does(self):
        with patch.object(special_cells, 'noentry_answered', lambda colour, *a, **k: (True, '')):
            got = spin_one.start_end_marks(frame('slash-p2a'), ['--first-combos=3+'], None)
        self.assertIn('--no-solvable=w', got['options'])
        self.assertEqual(sorted(got['exempt']), sorted(P2A))
        self.assertEqual(got['marked']['blocked'], ['Water'])
        plain = spin_one.start_end_marks(frame('sticky-relic'), ['--first-combos=3+'], None)
        self.assertEqual((plain['options'], plain['exempt'], plain['marked']), (['--first-combos=3+'], {}, None))   # a board without a sign: as before

    def test_first_wave_no_alone_is_refused(self):
        f = old('r-u1')
        marked = turn.mark_info(f)
        cells = [x for x in marked['flags'] if x.startswith('--mark-cells')]
        log = Path(tempfile.mkdtemp()) / 'plan.log'
        path, _ = turn.dry(f, ['--max-path=16', '--beam=300', '--first-wave-no=w', *cells], 60, log)
        text = log.read_text(encoding='utf-8-sig')
        self.assertRegex(text, r'FIRST_WAVE_NO_RESULT=Water:0 ok')
        with patch.object(special_cells, 'noentry_answered', lambda colour, *a, **k: (True, '')):
            with self.assertRaisesRegex(special_cells.Refused, r'FIRST_WAVE_NO= alone is not enough.*--no-solvable=w'):
                gate(f, text, path)
            log2 = Path(tempfile.mkdtemp()) / 'plan.log'
            path2, _ = turn.dry(f, ['--max-path=16', '--beam=300', '--no-solvable=w', *cells], 60, log2)
            text2 = log2.read_text(encoding='utf-8-sig')
            gate(f, text2, path2)
            for bad in (text2.replace('NO_SOLVABLE_RESULT=Water:0 ok', 'NO_SOLVABLE_RESULT=Water:3 ok'), re.sub(r'^\[TOS\] NO_SOLVABLE_RESULT=.*\n', '', text2, flags=re.M),
                        text2.replace('NO_SOLVABLE=Water', 'NO_SOLVABLE=Fire')):
                with self.assertRaisesRegex(special_cells.Refused, 'no-entry sign blocks Water'):
                    gate(f, bad, path2)

    def test_the_gate_asks_for_the_answer_of_the_colour(self):
        f = old('r-u1')
        marked, path, labels, text = plan_of(f)
        with patch.object(special_cells, 'noentry_answered', lambda colour, *a, **k: (False, 'no user answer (state no_solvable, colour water)')):
            with self.assertRaisesRegex(special_cells.Refused, 'A Water rune under a no-entry sign at 2,0'):
                gate(f, text, path)


class LockRule(unittest.TestCase):
    """Owner decision 2 of 2026-12-22: a plan never clears a locked rune."""
    def test_the_fast_loop_asks_for_the_largest_penalty_and_stops_a_plan_that_clears_one(self):
        marked, path, labels, text = plan_of(old('v2'))
        self.assertIn('--avoid-clear-penalty=99', marked['flags'])
        self.assertRegex(text, r'AVOID_CLEAR=Wood penalty=99')
        record = {}
        turn.check_marked_plan(marked, path, labels, text, record)
        self.assertEqual(record['locked_cleared_predicted'], 0)
        bad = re.sub(r'locked_cleared=0 attack_loss_percent=0', 'locked_cleared=1 attack_loss_percent=20', text)
        with self.assertRaisesRegex(Stop, r'plan_handoff:locked_runes_cleared:1: .*never clears a locked rune \(limit 0\)'):
            turn.check_marked_plan(marked, path, labels, bad, {})

    def test_a_typed_penalty_is_not_doubled(self):
        f = old('v2')
        self.assertEqual([x for x in turn.mark_info(f, ['--avoid-clear-penalty=20'])['flags'] if 'penalty' in x], [])

    def test_the_gate_refuses_a_plan_that_clears_a_locked_rune(self):
        f = old('v2')
        marked, path, labels, text = plan_of(f)
        gate(f, text, path)
        bad = re.sub(r'locked_cleared=0 attack_loss_percent=0', 'locked_cleared=2 attack_loss_percent=40', text)
        with self.assertRaisesRegex(special_cells.Refused, r'clears 2 locked rune\(s\).*limit 0.*HAND'):
            gate(f, bad, path)
        with patch.object(special_cells, 'LOCKED_CLEAR_LIMIT', 2):   # the limit is what refuses
            gate(f, bad, path)


class StickyReader(unittest.TestCase):
    CASES = (('sticky-b4w5', {(0, 2): 'Water', (3, 3): 'Light'}), ('sticky-b5w5', {(2, 1): 'Dark', (3, 3): 'Heart'}), ('sticky-b5w5-gate', {(2, 1): 'Dark', (3, 3): 'Heart'}),
             ('sticky-relic', {(2, 3): 'Water', (1, 4): 'Heart'}))

    def test_the_glow_haze_gives_the_cells_and_the_ring_gives_the_colour(self):
        for name, truth in self.CASES:
            f = frame(name)
            self.assertEqual(sorted(marks.sticky_look(f)), sorted(truth), name)
            self.assertEqual({c: marks.sticky_colour(f, *c)[0] for c in truth}, truth, name)

    def test_boards_without_a_sticky_rune_have_no_haze(self):
        for name in ('slash-p2a', 'slash-p2b', 'glass-cd399'):
            self.assertEqual(marks.sticky_look(frame(name)), {}, name)
        for name in ('r-u1', 'v2', 'b-now', 'w5'):
            self.assertEqual(marks.sticky_look(old(name)), {}, name)

    def test_a_shocked_rune_has_the_same_haze(self):
        """Why the picture cannot name the kind: the shocked Dark of a15b1w3 is hazy too."""
        f = frame('shocked-a15b1w3-gate')
        self.assertEqual(list(marks.sticky_look(f)), [(4, 4)])
        self.assertIn((4, 4), marks.find_shocked(f))

    def test_heart_needs_its_symbol_and_fire_and_wood_have_no_sample(self):
        import symbol_runes
        f = frame('sticky-b5w5')
        with patch.object(symbol_runes, 'read_symbol', lambda *a: (None, 0.4, 0.1)):
            name, why = marks.sticky_colour(f, 3, 3)
        self.assertIsNone(name)
        self.assertIn('Heart needs a confident Heart symbol', why)
        with patch.object(symbol_runes, 'read_symbol', lambda *a: ('Light', 0.9, 0.5)):
            self.assertIsNone(marks.sticky_colour(f, 2, 1)[0])   # the ring says Dark, a confident symbol says Light: no answer
        g = frame('glass-cd399')
        for cell, colour in (((5, 1), 'Fire'), ((2, 1), 'Light'), ((1, 0), 'Water')):   # plain runes: the ring rule itself, colour by colour
            name, why = marks.sticky_colour(g, *cell)
            self.assertEqual(name, None if colour == 'Fire' else colour, (cell, why))
        self.assertIn('no sticky Fire rune was ever recorded', marks.sticky_colour(g, 5, 1)[1])
        with patch.object(marks, 'ring_shares', lambda *a: dict(Water=0.02, Fire=0.0, Wood=0.95, Light=0.03, Dark=0.0, Heart=0.0, n=600)):
            self.assertIn('no sticky Wood rune', marks.sticky_colour(g, 0, 0)[1])
        with patch.object(marks, 'ring_shares', lambda *a: dict(Water=0.6, Fire=0.0, Wood=0.4, Light=0.0, Dark=0.0, Heart=0.0, n=600)):
            self.assertIsNone(marks.sticky_colour(g, 0, 0)[0])   # below STICKY_RING_MIN
        with patch.object(marks, 'ring_shares', lambda *a: None):
            self.assertIsNone(marks.sticky_colour(g, 0, 0)[0])


def glow(cells):
    """A stand-in for the cell reader: it flags CELLS as a glow (`Water^`), as on the recorded frames."""
    return lambda frame, *a, **k: [(x, y, 'Water^') for x, y in cells]


class StickyPlanning(unittest.TestCase):
    """turn.sticky_marks: what spin.sh and turn.py pass to the solver. The answers are the tracked ones (sticky: do not touch)."""
    def marks_of(self, name, declared, cells, answers=None, **kw):
        answers = Rules({('water', 'sticky'): DO_NOT_TOUCH} if answers is None else answers)
        with patch.object(special_cells, 'inspect', glow(cells)), patch.object(turn, 'enhanced_marks', lambda f: ({}, [])), patch.object(special_cells.PreTouch, '_rules', lambda self: answers):
            return turn.sticky_marks(frame(name), declared, **kw)

    def test_the_tracked_answers_of_the_user_open_the_kind(self):
        """Without a stand-in: the tracked catalogue holds the user's answers sticky / do not touch (2026-12-09), and its three free-text sticky answers change nothing."""
        review = Path(tempfile.mkdtemp()) / 'datasets' / 'review'
        import shutil
        shutil.copytree(ROOT / 'phone' / 'datasets' / 'labelled', review.parent / 'labelled')
        with patch.object(special_cells, 'inspect', glow([(2, 3), (1, 4)])), patch.object(turn, 'enhanced_marks', lambda f: ({}, [])):
            self.assertEqual(turn.sticky_marks(frame('sticky-relic'), False, review=review)[0], {(2, 3): 'Water', (1, 4): 'Heart'})

    def test_declared_cells_play_as_their_ring_colour(self):
        got, lines = self.marks_of('sticky-b4w5', True, [(0, 2), (3, 3)])
        self.assertEqual(got, {(0, 2): 'Water', (3, 3): 'Light'})
        self.assertTrue(any('the operator declared the kind' in line for line in lines))
        got, _ = self.marks_of('sticky-b5w5', True, [(2, 1), (3, 3)])
        self.assertEqual(got, {(2, 1): 'Dark', (3, 3): 'Heart'})

    def test_without_the_declaration_a_look_far_from_the_answered_examples_stops_by_name(self):
        for name, cells in (('sticky-b4w5', [(0, 2), (3, 3)]), ('sticky-b5w5', [(2, 1), (3, 3)])):
            with self.assertRaisesRegex(Stop, r'sticky_look_unnamed:\d,\d \d,\d: .*--sticky.*--dissolve-later'):
                self.marks_of(name, False, cells)

    def test_the_answered_look_of_the_relic_board_needs_no_declaration(self):
        got, lines = self.marks_of('sticky-relic', False, [(2, 3), (1, 4)])
        self.assertEqual(got, {(2, 3): 'Water', (1, 4): 'Heart'})
        self.assertTrue(any('close to a sticky example that the user answered' in line for line in lines))

    def test_a_shocked_rune_is_never_played_as_sticky(self):
        with self.assertRaisesRegex(Stop, 'sticky_looks_shocked:4,4'):
            self.marks_of('shocked-a15b1w3-gate', True, [(4, 4)])
        with self.assertRaisesRegex(Stop, 'sticky_look_unnamed:4,4'):
            self.marks_of('shocked-a15b1w3-gate', False, [(4, 4)])
        self.assertEqual(self.marks_of('shocked-a15b1w3-gate', False, [(4, 4)], skip=[(4, 4)]), ({}, []))   # named as shocked by the caller: not judged here

    def test_a_cell_that_the_tools_accepted_before_is_not_judged(self):
        """Without the declaration. Work order 175 (issue #169): a declared cell with the haze is never dropped, also when it is a confirmed enhanced rune or the reader flags nothing."""
        self.assertEqual(self.marks_of('sticky-b4w5', False, []), ({}, []))   # the reader flags no glow: the old path decides
        cells = {(0, 2): 'Water', (3, 3): 'Light'}
        with patch.object(special_cells, 'inspect', glow([(0, 2), (3, 3)])), patch.object(turn, 'enhanced_marks', lambda f: ({(0, 2): 'w', (3, 3): 'l'}, [])), \
                patch.object(special_cells.PreTouch, '_rules', lambda self: Rules({('water', 'sticky'): DO_NOT_TOUCH})):
            self.assertEqual(turn.sticky_marks(frame('sticky-b4w5'), False), ({}, []))   # confirmed enhanced runes: as before
            self.assertEqual(turn.sticky_marks(frame('sticky-b4w5'), True, must=True)[0], cells)
        self.assertEqual(self.marks_of('sticky-b4w5', True, [])[0], cells)
        self.assertEqual(self.marks_of('glass-cd399', True, [])[0], {})

    def test_the_other_stops_have_names(self):
        with patch.object(marks, 'sticky_colour', lambda *a: (None, 'the ring names no colour')):
            with self.assertRaisesRegex(Stop, r'sticky_colour_unreadable:0,2 \(the ring names no colour\); 3,3'):
                self.marks_of('sticky-b4w5', True, [(0, 2), (3, 3)])
        with patch.object(marks, 'STICKY_MAX', 1):
            with self.assertRaisesRegex(Stop, 'sticky_too_many'):
                self.marks_of('sticky-b4w5', True, [(0, 2), (3, 3)])
        with self.assertRaisesRegex(Stop, 'sticky_answer_missing:0,2 3,3'):
            self.marks_of('sticky-b4w5', True, [(0, 2), (3, 3)], answers={})

    def test_the_flags_keep_the_route_out_and_the_second_guard_reads_the_plan(self):
        cells = {(0, 2): 'Water', (3, 3): 'Light'}
        flags = turn.sticky_flags(['--first-combos=3+', '--stop-cell=1,1'], cells)
        self.assertEqual(flags, ['--first-combos=3+', '--stop-cell=1,1+0,2+3,3', '--no-end-cell=0,2+3,3'])
        self.assertEqual(turn.sticky_flags(['--beam=300'], {}), ['--beam=300'])
        labels = ['Fire'] * 30
        labels[2 * 6 + 0], labels[3 * 6 + 3] = 'Water', 'Light'
        turn.sticky_plan_check(cells, labels, [(1, 1), (1, 2)])
        for path in ([(0, 2), (1, 2)], [(1, 2), (0, 2)], [(2, 3), (3, 3), (4, 3)]):
            with self.assertRaisesRegex(Stop, 'plan_sticky_cell'):
                turn.sticky_plan_check(cells, labels, path)
        labels[3 * 6 + 3] = 'Heart'
        with self.assertRaisesRegex(Stop, 'plan_sticky_cell:3,3'):
            turn.sticky_plan_check(cells, labels, [(1, 1), (1, 2)])

    def test_the_solver_never_enters_the_cells(self):
        """The real solver on the recorded board with the flags of the tool: no start, no pass, no end on a sticky cell."""
        truth = 'wldhlg/ggwdgf/wgfgdl/wdhlld/flwfhl'.replace('/', '')
        flags = turn.sticky_flags(['--max-moves=30', '--search-ms=0', '--search-states=400000'], {(0, 2): 'Water', (3, 3): 'Light'})
        log = Path(tempfile.mkdtemp()) / 'plan.log'
        path, labels = turn.dry(frame('sticky-b4w5'), flags + ['--mark-cells=' + '+'.join(f'{i % 6},{i // 6}:{c}' for i, c in enumerate(truth))], 60, log)
        text = log.read_text(encoding='utf-8-sig')
        self.assertRegex(text, r'NO_END_CELLS=0,2 3,3')
        self.assertFalse({(0, 2), (3, 3)} & set(map(tuple, path)))
        self.assertEqual([turn.LETTER[v] for v in labels], list(truth))


class StickyGate(unittest.TestCase):
    """PreTouch._sticky (spin.sh) and special_cells.sticky_gate (turn.py): the picture test on every capture."""
    B5 = {(2, 1): 'Dark', (3, 3): 'Heart'}
    ROUTE = [(0, 0), (1, 0), (1, 1)]

    def setUp(self):
        answered = patch.object(special_cells.PreTouch, '_rules', lambda self: Rules({('water', 'sticky'): DO_NOT_TOUCH}))
        answered.start()
        self.addCleanup(answered.stop)

    def test_the_declared_cells_pass_on_both_captures(self):
        for name in ('sticky-b5w5', 'sticky-b5w5-gate'):
            notes = special_cells.sticky_gate(frame(name), self.ROUTE, '', self.B5)
            self.assertTrue(any('sticky cells 2,1 3,3: declared by the operator' in n for n in notes), name)
        special_cells.sticky_gate(frame('sticky-b4w5'), self.ROUTE, '', {(0, 2): 'Water', (3, 3): 'Light'})

    def test_a_route_that_starts_on_passes_or_ends_on_a_sticky_cell_is_refused(self):
        for route in ([(2, 1), (2, 0)], [(2, 0), (2, 1), (2, 2)], [(3, 2), (3, 3)]):
            with self.assertRaisesRegex(special_cells.Refused, 'The route enters sticky cell'):
                special_cells.sticky_gate(frame('sticky-b5w5'), route, '', self.B5)
        with self.assertRaisesRegex(special_cells.Refused, 'no plan route'):
            special_cells.sticky_gate(frame('sticky-b5w5'), None, '', self.B5)

    def test_every_change_of_the_picture_is_refused(self):
        f = frame('sticky-b5w5')
        with self.assertRaisesRegex(special_cells.Refused, 'Declared sticky but no glow haze on this capture: 0,0'):
            special_cells.sticky_gate(f, self.ROUTE[1:], '', {**self.B5, (0, 0): 'Dark'})
        with self.assertRaisesRegex(special_cells.Refused, 'glow haze that the plan does not treat as sticky: 3,3'):
            special_cells.sticky_gate(f, self.ROUTE, '', {(2, 1): 'Dark'})
        with self.assertRaisesRegex(special_cells.Refused, r'The sticky cell 3,3 was planned as Dark but .* its ring reads Heart'):
            special_cells.sticky_gate(f, self.ROUTE, '', {(2, 1): 'Dark', (3, 3): 'Dark'})
        rows = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join('Light' if (x, y) == (2, 1) else 'Heart' if (x, y) == (3, 3) else 'Fire' for x in range(6)) for y in range(5))
        with self.assertRaisesRegex(special_cells.Refused, r'The plan has l at \(2, 1\) but the rune under the sticky glow is Dark'):
            special_cells.sticky_gate(f, self.ROUTE, rows, self.B5)
        special_cells.sticky_gate(f, self.ROUTE, rows.replace('Light', 'Dark'), self.B5)
        with self.assertRaisesRegex(special_cells.Refused, 'looks SHOCKED'):
            special_cells.sticky_gate(frame('shocked-a15b1w3-gate'), self.ROUTE, '', {(4, 4): 'Dark'})
        with patch.object(marks, 'STICKY_MAX', 1):
            with self.assertRaisesRegex(special_cells.Refused, '2 sticky cells declared, at most 1'):
                special_cells.sticky_gate(f, self.ROUTE, '', self.B5)

    def test_the_gate_needs_the_users_answer(self):
        with patch.object(special_cells.PreTouch, '_rules', lambda self: Rules({})):
            with self.assertRaisesRegex(special_cells.Refused, 'Rune state sticky at .*no user answer for the state sticky'):
                special_cells.sticky_gate(frame('sticky-b5w5'), self.ROUTE, '', self.B5)

    def test_spin_sh_hands_the_cells_to_the_gate_for_one_move_only(self):
        self.assertIsNone(special_cells.STICKY_DECLARED)
        special_cells.STICKY_DECLARED = {(2, 1): 'Dark'}
        try:
            self.assertEqual(special_cells.PreTouch(None).sticky, {(2, 1): 'Dark'})
            self.assertEqual(special_cells.PreTouch(None, sticky={}).sticky, {})
        finally:
            special_cells.STICKY_DECLARED = None
        with patch.object(spin_one, '_run', lambda *a: setattr(special_cells, 'STICKY_DECLARED', {(0, 0): 'Fire'})):
            spin_one.run(Path('.'), 'x', [])
        self.assertIsNone(special_cells.STICKY_DECLARED)
        self.assertEqual(spin_one.take_sticky(['--sticky', '--dry']), (['--dry'], True))
        self.assertEqual(spin_one.take_sticky(['--dry']), (['--dry'], False))
        self.assertEqual(special_cells.PreTouch(None).sticky, {})   # drag.py with a hand plan: no declared cell, the old rules


class StickyAnswers(unittest.TestCase):
    """Owner decision 5 of 2026-12-22: a stored answer that calls a rune sticky is read as sticky, do not touch."""
    def handling(self, answers):
        pre = special_cells.PreTouch(None, sticky={})
        pre.rules = Rules(answers)
        return pre._stop_answer('sticky', [(0, 0)]), pre.notes

    def test_a_sticky_answer_with_the_handling_normal_is_read_as_do_not_touch(self):
        for answers in ({('water', 'sticky'): ORDINARY}, {('water', 'sticky'): {ORDINARY, DO_NOT_TOUCH}}, {('water', 'sticky'): DO_NOT_TOUCH, ('heart', 'sticky'): ORDINARY}):
            got, notes = self.handling(answers)
            self.assertEqual(got, DO_NOT_TOUCH)
            self.assertTrue(any('owner decision of 2026-12-22' in n for n in notes))
        self.assertEqual(self.handling({('water', 'sticky'): DO_NOT_TOUCH}), (DO_NOT_TOUCH, []))

    def test_any_other_handling_and_no_answer_still_refuse(self):
        for answers in ({}, {('water', 'sticky'): 'unknown'}, {('water', 'sticky'): {'must clear', ORDINARY}}, {('water', 'sticky'): MOVABLE}):
            with self.assertRaises(special_cells.Refused):
                self.handling(answers)
        pre = special_cells.PreTouch(None, sticky={})
        pre.rules = Rules({('water', 'shot'): ORDINARY})
        with self.assertRaisesRegex(special_cells.Refused, 'only knows "do not touch"'):
            pre._stop_answer('shot', [(0, 0)])   # the decision is about sticky only

    def test_the_three_free_text_answers_of_the_catalogue_mark_their_pixels_as_sticky(self):
        import csv
        with (ROOT / 'phone/datasets/labelled/labels.csv').open(encoding='utf-8') as source:
            rows = [r for r in csv.DictReader(source) if 'sticky' in r['state'].lower() and r['state'] != 'sticky']
        self.assertEqual(sorted(r['handling'] for r in rows), [ORDINARY] * 3)
        worded = special_cells.sticky_worded(ROOT / 'phone' / 'datasets' / 'review')
        self.assertTrue({r['pixel_hash'] for r in rows} <= worded)
        full = np.zeros((2340, 1080, 3), np.uint8)
        full[1240 + 180 * 3:1420 + 180 * 3, 360:540] = cv2.imread(str(ROOT / 'phone/datasets/labelled' / rows[0]['crop']))   # the answered pixels at cell 2,3
        b = special_cells.layout.load().board()
        self.assertEqual((b['top'] + 3 * b['cell'], b['left'] + 2 * b['cell'], b['cell']), (1240 + 540, 360, 180))
        pre = special_cells.PreTouch(None, review=ROOT / 'phone' / 'datasets' / 'review', route=[(0, 0), (1, 0)], sticky={})
        pre._sticky_by_answer(full)
        self.assertTrue(any('a stored user answer calls these pixels sticky' in n for n in pre.notes))
        for route in ([(2, 3), (2, 2)], [(1, 3), (2, 3)], None):
            bad = special_cells.PreTouch(None, review=ROOT / 'phone' / 'datasets' / 'review', route=route, sticky={})
            with self.assertRaisesRegex(special_cells.Refused, 'A stored user answer calls the rune at 2,3 sticky'):
                bad._sticky_by_answer(full)
        self.assertEqual(special_cells.sticky_worded(Path(tempfile.mkdtemp()) / 'review'), set())   # no store: nothing
        import known_states
        self.assertFalse(known_states.KnownStates(Path(tempfile.mkdtemp()) / 'review', public=ROOT / 'phone/datasets/labelled', provisional=None).covered(
            (ROOT / 'phone/datasets/labelled' / rows[0]['crop']).read_bytes())[0])   # and such an answer never covers its cell as a normal rune


class TurnShock(unittest.TestCase):
    """Issue #12: the fast loop with named shocked cells (fixtures of work order 90: the reference of a15b1w3 is a dim phase, the capture before the touch a bright one)."""
    FLAGS = ['--dissolve-later=4,4', '--first-wave-no=d']

    def shot(self, name):
        return cv2.imread(str(HERE / 'fixtures' / 'wo90' / 'shocked' / f'{name}.png'))

    def args(self, **kw):
        return SimpleNamespace(run_dir=Path(tempfile.mkdtemp()), shocked_series_paths=(), sticky=False, **kw)

    def test_the_named_cell_plays_as_its_colour_when_the_capture_shows_it_shocked(self):
        with patch.object(special_cells, 'inspect', glow([(4, 4)])), patch.object(turn, 'enhanced_marks', lambda f: ({}, [])):
            got = turn.animated_cells(self.args(), self.shot('a15b1w3-gate'), self.FLAGS)
        self.assertEqual((got.shocked, got.shocked_colours, got.sticky, got.cells), ([(4, 4)], {(4, 4): 'Dark'}, {}, ((4, 4),)))
        self.assertEqual(got.solver(['--beam=300']), ['--beam=300', '--mark-cells=4,4:d'])
        with self.assertRaisesRegex(Stop, 'shocked_not_seen: 4,4 .*capture again'):
            turn.animated_cells(self.args(), self.shot('a15b1w3'), self.FLAGS)
        with self.assertRaisesRegex(Stop, 'shocked_colour'):
            turn.animated_cells(self.args(), self.shot('a15b1w3-gate'), ['--dissolve-later=4,4'])

    def test_a_board_without_such_cells_is_untouched(self):
        with patch.object(turn.marks, 'sticky_look', lambda f: {}):
            got = turn.animated_cells(self.args(), self.shot('a15b1w3-gate'), ['--first-combos=3+'])
        self.assertEqual((got.flags, got.cells, got.lines), (['--first-combos=3+'], (), []))
        self.assertEqual(got.solver(['--beam=300']), ['--beam=300'])
        self.assertEqual(got.check_plan(None, [(0, 0)], [], ''), [])
        got.check_live(None)

    def test_the_plan_and_both_captures_are_judged(self):
        with patch.object(special_cells, 'inspect', glow([(4, 4)])), patch.object(turn, 'enhanced_marks', lambda f: ({}, [])):
            got = turn.animated_cells(self.args(), self.shot('a15b1w3-gate'), self.FLAGS)
        labels = ['Fire'] * 30
        labels[4 * 6 + 4] = 'Dark'
        notes = got.check_plan(self.shot('a15b1w3-gate'), [(0, 0), (1, 0)], labels, '')
        self.assertTrue(any('shocked cells 4,4' in n for n in notes))
        got.check_live(self.shot('a15b1w3-gate'))
        with self.assertRaisesRegex(Stop, 'shocked_refused:Named as shocked but not recognised as shocked'):
            got.check_live(self.shot('a15b1w3'))   # the dim phase before the touch: no move
        for path in ([(4, 4), (4, 3)], [(4, 3), (4, 4)], [(3, 4), (4, 4), (5, 4)]):
            with self.assertRaisesRegex(Stop, 'plan_shocked_cell:4,4'):
                got.check_plan(self.shot('a15b1w3-gate'), path, labels, '')
        with self.assertRaisesRegex(Stop, 'plan_shocked_cell:4,4'):
            got.check_plan(self.shot('a15b1w3-gate'), [(0, 0), (1, 0)], ['Fire'] * 30, '')

    def test_a_shocked_cell_under_another_mark_and_two_kinds_stop(self):
        got = turn.Animated([], {(4, 4): 'Dark'}, [(4, 4)])
        with self.assertRaisesRegex(Stop, 'shocked_under_mark: 4,4'):
            got.under_mark({(4, 4): 'd@'})
        got.under_mark({(0, 0): 'd@'})
        with self.assertRaisesRegex(Stop, 'sticky_under_mark: 0,2'):
            turn.Animated([], sticky={(0, 2): 'Water'}).under_mark({(0, 2): 'Water'})
        with patch.object(turn, 'sticky_marks', lambda *a, **k: ({(0, 0): 'Water'}, [])):
            with self.assertRaisesRegex(Stop, 'sticky_with_shocked'):
                turn.animated_cells(self.args(), self.shot('a15b1w3-gate'), self.FLAGS)

    def test_more_than_six_cells_need_the_proof_of_a_series(self):
        seven = [(x, 0) for x in range(6)] + [(0, 1)]
        with patch.object(spin_one, 'shocked_with_series', lambda flags, frame, series: (flags, {c: 'Dark' for c in seven}, seven, [])):
            with self.assertRaisesRegex(Stop, 'shocked_too_many: 7 shocked cells; at most 6 without a series'):
                turn.animated_cells(self.args(), self.shot('a15b1w3-gate'), self.FLAGS)
        with self.assertRaisesRegex(ValueError, 'List 1 to 6 animated cells'):
            drag.take_animated_option(['--animated', ' '.join(f'{x},{y}' for x, y in seven)])   # unknown animation stays at 6

    def test_the_options(self):
        run = tempfile.mkdtemp()
        ref = str(HERE / 'fixtures' / 'turn-plain.png')
        base = [run, '--wave-ref', ref]
        self.assertTrue(turn.options([*base, '--sticky']).sticky)
        self.assertEqual(turn.options(base).shocked_series_paths, ())
        files = []
        for i in range(4):
            files.append(str(Path(run) / f'sh{i}.raw'))
            Path(files[-1]).write_bytes(bytes([i]) * 16)
        self.assertEqual(turn.options([*base, '--shocked-series', ','.join(files)]).shocked_series_paths, tuple(files))
        for bad, why in (([*base, '--max-turns', '2', '--shocked-series', ','.join(files)], 'holds for one move'), ([*base, '--shocked-series', ','.join(files[:3])], '4 to 8 capture files'),
                         ([*base, '--shocked-series', ','.join(files[:3] + [files[0]])], 'same file twice'), ([*base, '--sticky', '--shocked-series', ','.join(files)], 'two kinds of stop cells'),
                         ([*base, '--sticky', '--dissolve-later', '1,1'], 'two kinds of stop cells'), ([*base, '--shocked-series', ','.join(files[:3] + [str(Path(run) / 'none.raw')])], 'No such capture')):
            with self.assertRaisesRegex(ValueError, why):
                turn.options(bad)
        with self.assertRaisesRegex(ValueError, 'two kinds of stop cells'):
            spin_one._run(Path(run), 'x', ['--sticky', '--dissolve-later=1,1'])

    def test_a_series_of_an_older_move_is_refused(self):
        import os
        import time
        a = self.args()
        files = []
        for i in range(4):
            files.append(str(a.run_dir / f'sh{i}.raw'))
            Path(files[-1]).write_bytes(bytes([i]) * 16)
            os.utime(files[-1], (time.time() - 60, time.time() - 60))
        loop = a.run_dir / 'turn-loop-1'
        loop.mkdir()
        (loop / 'turn-001.gate.raw').write_bytes(b'x')   # a move of the fast loop after the series
        a.shocked_series_paths = tuple(files)
        with self.assertRaisesRegex(Stop, 'shocked_series_not_fresh: .*older than the last move of a turn.py loop'):
            turn.animated_cells(a, self.shot('a15b1w3-gate'), [])


class Glass(unittest.TestCase):
    """Issue #79: a glass rune under the GO tag or the END mark."""
    def test_the_shield_mark_stays_and_the_two_readers_must_agree(self):
        shielded = {(3, 4): 'g@', (5, 3): 'g@', (4, 1): 'g@'}
        self.assertEqual(turn.shield_under_marks(shielded, {(3, 4): 'Wood', (5, 3): 'Wood', (0, 0): 'Fire'}), {(0, 0): 'Fire'})
        self.assertEqual(turn.shield_under_marks({}, {(3, 4): 'Wood'}), {(3, 4): 'Wood'})
        with self.assertRaisesRegex(Stop, 'shield_colour_differs_under_mark:5,3: the shield reader says Wood, the reader of the mark says Water'):
            turn.shield_under_marks(shielded, {(3, 4): 'Wood', (5, 3): 'Water'})

    def test_the_plan_lists_the_mark_cells_as_shielded(self):
        """The solver with the marks as spin_one.py now passes them (the shield mark is the one entry of a mark cell): SHIELD_CELLS holds the GO and the END cell."""
        shield = {(4, 1), (5, 3), (3, 4)}
        cells = '4,1:g@+5,3:g@+3,4:g@+4,4:d'   # the cells that the reader refuses on this board: three glass Wood runes (two under GO and END) and the enhanced Dark at 4,4
        done = turn.sp.run(['node', str(turn.PHONE / 'autospin.js'), '--spin-frame', '--dry', '--raw-board-log', '--start=3,4', '--end=5,3', '--shield-rule=keep_one', '--max-moves=30', '--search-ms=0',
                            '--search-states=400000', '--mark-cells=' + cells], input=turn.frame_input(frame('glass-cd399')), stdout=turn.sp.PIPE, stderr=turn.sp.STDOUT)
        text = done.stdout.decode('utf-8', 'replace')
        self.assertEqual(special_cells.shield_cells(text), shield, text[-600:])
        self.assertRegex(text, r'SHIELD_RESULT=cleared \d of 3 .*rule keep_one ok')
        old_order = cells + '+3,4:g+5,3:g'   # what spin_one.py sent before: the plain colour of the mark after the shield mark
        done = turn.sp.run(['node', str(turn.PHONE / 'autospin.js'), '--spin-frame', '--dry', '--raw-board-log', '--start=3,4', '--end=5,3', '--shield-rule=keep_one', '--max-moves=30', '--search-ms=0',
                            '--search-states=400000', '--mark-cells=' + old_order], input=turn.frame_input(frame('glass-cd399')), stdout=turn.sp.PIPE, stderr=turn.sp.STDOUT)
        self.assertEqual(special_cells.shield_cells(done.stdout.decode('utf-8', 'replace')), {(4, 1)})

    def spark(self):
        """The Fire rune above END (cd399 5,2) with its best Fire exemplar and the strip that faces the mark."""
        board = drag.board(frame('glass-cd399'))
        cell = turn.tiles(board)[2 * 6 + 5]
        strip = np.zeros((90, 90), bool)
        strip[45:] = True
        best = min((ex for base, ex in turn.atlas() if base == 'Fire'), key=lambda ex: int((turn.cell_difference(cell, ex) > turn.CELL_STRONG).sum()))
        return cell, best, strip

    def test_a_red_spark_on_a_red_rune_is_a_sliver(self):
        cell, example, strip = self.spark()
        strong = (turn.cell_difference(cell, example) > turn.CELL_STRONG) & strip
        self.assertGreater(int(strong.sum()), turn.CELL_MAX_STRONG)   # the stop of before: 66 pixels against the limit 45
        slivers = turn.spark_slivers(cell, example, strip, 'end')
        self.assertFalse((strong & ~slivers).any())
        with patch.object(turn, 'SLIVER_ADDED_FULL', 200):   # the new rule is what excuses it
            self.assertGreater(int((strong & ~turn.spark_slivers(cell, example, strip, 'end')).sum()), turn.CELL_MAX_STRONG)
        self.assertGreater(int((strong & ~turn.spark_slivers(cell, example, strip, 'go')).sum()), turn.CELL_MAX_STRONG)   # red light is not the light of GO

    def test_the_full_channel_rule_is_narrow(self):
        """Synthetic patches on a flat exemplar: only light that fills its channel counts, and every other condition of a sliver stays."""
        example = np.full((90, 90, 3), (0, 0, 160), np.uint8)
        strip = np.ones((90, 90), bool)

        def left(colour, shape=(slice(40, 48), slice(40, 49)), kind='end'):
            cell = example.copy()
            cell[shape] = colour
            strong = turn.cell_difference(cell, example) > turn.CELL_STRONG
            return int((strong & ~turn.spark_slivers(cell, example, strip, kind)).sum())

        self.assertEqual(left((0, 0, 255)), 0)            # +95 on a full channel
        self.assertGreater(left((0, 0, 245)), 0)          # +85 but the channel is not full
        self.assertGreater(left((0, 0, 255), (slice(30, 60), slice(30, 60))), 0)   # a blob is no sliver
        self.assertGreater(left((0, 0, 255), kind='go'), 0)
        dark = np.full((90, 90, 3), (60, 60, 160), np.uint8)
        cell = dark.copy()
        cell[40:48, 40:49] = (0, 0, 255)   # fills red but darkens the other channels by 60: a changed rune, not added light
        self.assertGreater(int(((turn.cell_difference(cell, dark) > turn.CELL_STRONG) & ~turn.spark_slivers(cell, dark, strip, 'end')).sum()), 0)


class SignTest(unittest.TestCase):
    """The open point of work order 116: a no-entry sign over a rune with the 淨化印記 mark is refused by rule."""
    def cells(self):
        strip = cv2.imread(str(FX / 'sign-cells.png'))
        f = np.zeros((1170, 540, 3), np.uint8)
        f[620:710] = strip   # row 0: three signed marked Light runes, three clean marked Light runes
        return f

    def test_the_sign_dims_the_rune_and_a_clean_marked_rune_passes(self):
        f = self.cells()
        for x in range(3):
            self.assertRegex(marks.sign_over(f, x, 0), r'the rune is dimmed \(disc saturation \d+, value 1[34]\d')
        for x in range(3, 6):
            self.assertIsNone(marks.sign_over(f, x, 0))
        self.assertRegex(marks.sign_over(frame('slash-p2a'), 2, 0), 'the grey no-entry sign is on it')

    def test_the_exception_rule_for_the_mark_refuses_the_signed_rune_by_rule(self):
        f = self.cells()
        rows = '\n'.join(f'[TOS] BOARD_ROW{y}=Light,Light,Light,Light,Light,Light' for y in range(5))
        for x in range(3):
            pre = special_cells.PreTouch(None, plan_text=rows, allow_marks=[(x, 0)], under=lambda frame: {(x, 0): 'Light'}, sticky={})
            with self.assertRaisesRegex(special_cells.Refused, rf'The marked rune at {x},0 is not a clean rune: the rune is dimmed'):
                pre._exception_cells(f)
        for x in range(3, 6):
            pre = special_cells.PreTouch(None, plan_text=rows, allow_marks=[(x, 0)], under=lambda frame: {(x, 0): 'Light'}, sticky={})
            self.assertEqual(pre._exception_cells(f), {(x, 0)})
        with patch.object(marks, 'CLEAN_V', 100), patch.object(marks, 'CLEAN_S', 100):   # the limits are what refuse
            pre = special_cells.PreTouch(None, plan_text=rows, allow_marks=[(0, 0)], under=lambda frame: {(0, 0): 'Light'}, sticky={})
            self.assertEqual(pre._exception_cells(f), {(0, 0)})


class StickyDefender(unittest.TestCase):
    """Round 2 (review 127, Medium 1): the sticky defender by its TRUE name. Its entry of the defender list lists `--sticky` (route tool+hand): with the option the name goes on as `--waves-read
    --sticky` does, without it the name stops as before. The recorded wave (arena-1214/cmd/b4w5) through both tools: test_wo127_replay.py and test_wo127_replay_turn.py."""
    NAME = '夸父'

    def loop(self, name, sticky):
        return SimpleNamespace(wave=5, team=None, use_team_ignores=False, defender_pending=name, flags=['--beam=800'], move_time=None, time_cut_ms=None, wave_move_time=None,
                               stage=dict(waves=[1, 2, 3, 4, 5]), wave_outline={}, sticky=sticky)

    def icon(self):
        import defender
        return cv2.imread(str(defender.FIXTURES / 'frames' / 'w86_splash_grey.png'))   # the greyed sticky icon of the recorded waves (work order 86)

    def test_the_entry_stops_by_its_name_alone_and_goes_on_with_the_option(self):
        import defender_list as dl
        e = dl.lookup(self.NAME)
        self.assertEqual((e['key'], e['move']['route'], e['move']['flags']), ('sticky', 'tool+hand', ['--sticky']))
        self.assertTrue(dl.stops(e))                        # the name alone: still the stop
        self.assertFalse(dl.stops(e, ('--sticky',)))
        self.assertIsNone(dl.stop_text(e, ('--sticky',)))
        self.assertRegex(dl.stop_text(e), r'^plan_handoff:defender_list:sticky: the route of this defender is `tool\+hand` and the tools play it only with --sticky .*still a stop')
        other = dl.lookup('黑嘉嘉')                           # a route `stop` is not opened by any option
        self.assertTrue(dl.stops(other, ('--sticky',)))
        self.assertRegex(dl.stop_text(other, ('--sticky',)), r'^plan_handoff:defender_list:disguise-runes: the route of this defender is `stop`: ')
        entries = dl.current()['entries']
        self.assertEqual([x['key'] for x in entries if dl.needs(x)], ['sticky'])                      # no other entry lists an option of the tools
        self.assertEqual([x['key'] for x in entries if dl.stops(x)], ['sticky', 'disguise-runes'])   # the same two entries that stopped before round 2

    def test_the_list_takes_the_option_only_with_the_route_tool_and_hand(self):
        import defender_list as dl
        import json
        for route in ('tool', 'hand'):
            data = json.loads(dl.PATH.read_text(encoding='utf-8-sig'))
            dl.entry(data, 'sticky')['move']['route'] = route
            path = Path(tempfile.mkdtemp()) / 'defenders.json'
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, r'the route of such an entry is tool\+hand'):
                dl.load(path)

    def test_spin_sh_stops_on_the_name_alone_and_hands_its_option_to_the_list(self):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(Stop, 'plan_handoff:defender_list:sticky: .*only with --sticky'):
                spin_one.named_defender(self.NAME)
            self.assertEqual(spin_one.named_defender(self.NAME, ('--sticky',))['key'], 'sticky')
        seen = []

        def named(name, typed=()):
            seen.append((name, typed))
            raise Stop('seen')
        with patch.object(spin_one, 'named_defender', named):
            for flags in (['--defender=' + self.NAME, '--sticky'], ['--defender=' + self.NAME]):
                with self.assertRaisesRegex(Stop, 'seen'):
                    spin_one._run(Path(tempfile.mkdtemp()), 'x', flags)
        self.assertEqual(seen, [(self.NAME, ('--sticky',)), (self.NAME, ())])

    def test_the_fast_loop_stops_on_the_name_alone_and_plays_the_name_with_the_option_as_it_plays_the_icon(self):
        import contextlib
        import io
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(Stop, r'plan_handoff:defender_list:sticky: .*only with --sticky'):
                turn.defender_flags(self.loop(self.NAME, False), self.icon(), {}, {}, None)
            named, read = {}, {}
            self.assertEqual(turn.defender_flags(self.loop(self.NAME, True), self.icon(), named, {}, None), ['--beam=800'])   # no flag is added: the cells come from every capture
            self.assertEqual(turn.defender_flags(self.loop(None, True), self.icon(), read, {}, None), ['--beam=800'])         # --waves-read --sticky: the same
            self.assertIn('icon sticky and --sticky', named['icon_stop_opened'])
            self.assertEqual(named['icon_stop_opened'], read['icon_stop_opened'])
            with self.assertRaisesRegex(Stop, r'plan_handoff:defender_skill:sticky: .*--sticky'):
                turn.defender_flags(self.loop(None, False), self.icon(), {}, {}, None)   # the icon alone still stops, and its reason names the option


    def test_a_second_mark_beside_the_sticky_icon_stops_and_its_rule_must_be_typed_too(self):
        """Issue #110: the entry says `--sticky` and nothing about the runes. The text of the stop named only the flags of the entry, so the rule of the second mark was lost in the command."""
        import defender
        import defender_list as dl
        e = dl.lookup(self.NAME)
        self.assertEqual(dl.contradicts(e, ('--first-wave-no=d',)), [])          # an option of the tools is no demand: bridge/rules.py then asks the user for the rule of the mark
        self.assertEqual(dl.second_rule(e, ('--first-wave-no=d', '--total-combos=6+')), ['--first-wave-no=d'])
        self.assertEqual([x['key'] for x in dl.current()['entries'] if dl.second_rule(x, ('--first-wave-no=d',))], ['sticky'])
        for sticky in (True, False):
            with patch.object(defender, 'read', lambda f: defender.Reading('sticky', '', ['--first-wave-no=d', '--total-combos=6+'])), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(Stop) as stopped:
                    turn.defender_flags(self.loop(self.NAME, sticky), self.icon(), {}, {}, None)
            text = str(stopped.exception)
            self.assertTrue(text.startswith('plan_handoff:defender_list_conflict:sticky: '), text)
            self.assertIn('spin.sh --defender NAME --sticky --first-wave-no=d: type the rule of the icon too, and every --total-combos=N+', text)


class SendGuards(unittest.TestCase):
    """Issue #110: two guards had a test with the local recordings only (test_wo127_replay.py, test_wo127_replay_turn.py). Here fixture boards run through the real tools to the touch-down on the
    fake phone. The recorded frames end there: `post` is None."""
    def send(self, tool, planning, live):
        """(the touch packets, the printed text) of the call TOOL with the planning frame PLANNING and the capture before the touch LIVE."""
        raw = lambda image: cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()   # noqa: E731
        phone, text = fake_device.FakeDevice([fake_device.Scene('x', pre=[raw(planning)], gate=raw(live), post=None)], advance_on_drag=False), io.StringIO()
        with patch.object(turn, 'enhanced_marks', lambda f: ({}, [])), phone.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
            with contextlib.suppress(fake_device.RecordingEnded):
                tool()
        return [event for d in phone.drags for event in d.events], text.getvalue()

    def test_the_loop_judges_the_shocked_cell_again_on_the_capture_before_the_touch(self):
        bright, dim = (TurnShock().shot(name) for name in ('a15b1w3-gate', 'a15b1w3'))
        later = bright.copy()
        later[620:1070] = dim[620:1070]   # the same board, the shocked rune at 4,4 in its dim phase (the numbers above the board differ in the two fixtures: they are not the point here)
        labels, route = [turn.NAMES[c] for c in 'lwdfwfwdflhlldwffwdfglgwhhfldl'], [(0, 0), (1, 0)]
        hud = dict(hp=[120, 200], enemy_cd=[2], cd_complete=True, warnings=[], buttons=[], dialog=[], transition=False, result=False)

        def dry(frame, flags, timeout, log, *more):   # the search: a short route beside the shocked cell
            log.write_text('\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(labels[6 * y:6 * y + 6]) for y in range(5)) + '\n[TOS] DRY_RUN=1 (no touch sent)\n', encoding='utf-8')
            return route, labels

        def loop():
            run = Path(tempfile.mkdtemp())
            cv2.imwrite(str(run / 'ref.png'), bright)
            with patch.object(turn, 'dry', dry), patch.object(turn, 'scan', lambda f, reader: dict(hud)), patch.object(turn.screen, 'engine', lambda: None), patch.object(turn, 'shadow', lambda image: None):
                turn.main([str(run), '--wave-ref', str(run / 'ref.png'), '--dissolve-later', '4,4', '--first-wave-no', 'd'])
        touches, said = self.send(loop, bright, bright)
        self.assertTrue(touches, said)
        touches, said = self.send(loop, bright, later)
        self.assertEqual(touches, [], said)
        self.assertIn('shocked_refused:Named as shocked but not recognised as shocked', said)

    def test_spin_sh_refuses_a_go_end_board_that_changed_outside_the_marks(self):
        """Review 108 round 2, Low: with the answer of marked_board.check thrown away in the veto of spin.sh no test failed. ONE changed pixel far from the marks: the comparison of the send leaves
        some pixels to each cell, so only this veto can refuse the move. The two captures are the ones of a real send (the burst and the sparks differ)."""
        import test_wo108_marked_board as goend
        planning, live, _ = goend.pair('arena-c5w2')
        later = live.copy()
        later[625, 5] = (later[625, 5].astype(int) + 1) % 256
        for capture, sent in ((live, True), (later, False)):
            with self.subTest(sent=sent):
                run = Path(tempfile.mkdtemp())
                touches, said = self.send(lambda: spin_one.run(run, 'x', ['--search-ms=0', '--search-states=20000']), planning, capture)
                self.assertEqual(bool(touches), sent, said)
        self.assertIn('The GO/END board changed after planning: the board changed outside the GO and END marks: 1 pixels in the cells 0,0', said)

    def test_spin_sh_hands_the_sticky_cells_to_the_gate_of_the_send(self):
        """Without the hand-over the gate sees a glow haze that no plan knows, and it refuses the move."""
        run = Path(tempfile.mkdtemp())
        with patch.object(special_cells.PreTouch, '_rules', lambda self: Rules({('water', 'sticky'): DO_NOT_TOUCH})):
            touches, said = self.send(lambda: spin_one.run(run, 'x', ['--sticky', '--search-ms=0', '--search-states=20000']), frame('sticky-b5w5'), frame('sticky-b5w5-gate'))
        self.assertTrue(touches, said)
        self.assertIn('sticky cells 2,1 3,3: declared by the operator', (run / 'actions.log').read_text(encoding='utf-8'))


class Round2(unittest.TestCase):
    """Review 127, the Low rows that round 2 closed."""
    def test_a_declared_board_without_a_hazy_cell_stops_where_the_option_is_for_this_capture(self):
        planning = StickyPlanning()
        with self.assertRaisesRegex(Stop, 'sticky_declared_not_seen: .*no cell of this capture has the glow haze'):
            planning.marks_of('glass-cd399', True, [], must=True)
        self.assertEqual(planning.marks_of('glass-cd399', False, [], must=True), ({}, []))   # not declared: nothing changes
        self.assertEqual(planning.marks_of('sticky-b4w5', True, [(0, 2), (3, 3)], must=True)[0], {(0, 2): 'Water', (3, 3): 'Light'})
        self.assertEqual(planning.marks_of('glass-cd399', True, [])[1], ['STICKY declared (--sticky) but no cell of this capture has the glow haze: planned as an ordinary board'])
        import inspect
        self.assertIn('turn.sticky_marks(frame, sticky_declared, skip=shocked, must=True)', inspect.getsource(spin_one._run))   # spin.sh: every move (the replay row: test_wo127_replay.py)

    def test_the_first_capture_of_a_loop_run_must_show_a_sticky_cell_and_later_ones_need_not(self):
        answered = Rules({('water', 'sticky'): DO_NOT_TOUCH})
        a = SimpleNamespace(run_dir=Path(tempfile.mkdtemp()), shocked_series_paths=(), sticky=True)
        with patch.object(turn, 'enhanced_marks', lambda f: ({}, [])), patch.object(special_cells.PreTouch, '_rules', lambda self: answered):
            with patch.object(special_cells, 'inspect', glow([])):
                with self.assertRaisesRegex(Stop, 'sticky_declared_not_seen'):
                    turn.animated_cells(a, frame('glass-cd399'), [])
            self.assertFalse(getattr(a, 'sticky_seen', False))
            with patch.object(special_cells, 'inspect', glow([(0, 2), (3, 3)])):
                self.assertEqual(turn.animated_cells(a, frame('sticky-b4w5'), []).sticky, {(0, 2): 'Water', (3, 3): 'Light'})
            self.assertTrue(a.sticky_seen)
            with patch.object(special_cells, 'inspect', glow([])):   # a later turn of the same wave without a sticky rune: the log line, as before
                self.assertEqual(turn.animated_cells(a, frame('glass-cd399'), []).lines, ['STICKY declared (--sticky) but no cell of this capture has the glow haze: planned as an ordinary board'])
            b = SimpleNamespace(run_dir=a.run_dir, shocked_series_paths=(), sticky=False)
            with patch.object(special_cells, 'inspect', glow([])):
                self.assertEqual(turn.animated_cells(b, frame('glass-cd399'), []).cells, ())   # no declaration: nothing changes

    def test_the_declaration_ends_at_a_wave_change(self):
        import contextlib
        import io
        stage = dict(id='t', kind='arena', defaults={}, waves=[dict(mode='ordinary', solver={}, min_hp_percent=1)] * 3)
        a = SimpleNamespace(stage=stage, team=None, cli_hp_floor=1, mech_read={}, wave_refs=None, sticky=True)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            turn.apply_wave(a, 2)
            turn.apply_wave(a, 2)
            self.assertEqual((a.sticky, a.sticky_wave), (True, 2))
            turn.apply_wave(a, 3)
        self.assertFalse(a.sticky)
        self.assertIn('STICKY the declaration --sticky was for wave 2 and has ended: wave 3 is played without it', err.getvalue())
        b = SimpleNamespace(stage=stage, team=None, cli_hp_floor=1, mech_read={}, wave_refs=None, sticky=False)
        turn.apply_wave(b, 1)
        turn.apply_wave(b, 2)
        self.assertFalse(hasattr(b, 'sticky_wave'))   # a run without the option is untouched

    def test_a_locked_board_keeps_the_combo_policy(self):
        """Issue #163: the policy counts the locked runes since issue #96, so the tools do not turn it off any more (before #96 its plan cleared 6 locked runes of this board)."""
        f = old('v2')
        got = spin_one.start_end_marks(f, ['--combo-policy=auto', '--max-moves=40'], None)
        self.assertEqual(got['options'], ['--combo-policy=auto', '--max-moves=40', '--avoid-clear=g', '--avoid-clear-penalty=99'])
        log = Path(tempfile.mkdtemp()) / 'plan.log'
        path, labels = turn.dry(f, [*got['options'], '--mark-cells=' + '+'.join(f'{x},{y}:g' for x, y in got['marked']['locked'])], 60, log)
        text, record = log.read_text(encoding='utf-8-sig'), {}
        self.assertRegex(text, r'POLICY auto kind=locked ')
        turn.check_marked_plan(got['marked'], path, labels, text, record)
        self.assertEqual((record['locked_cleared_predicted'], len(got['marked']['locked'])), (0, 8))
        gate(f, text, path)

    def test_the_loop_itself_refuses_a_series_of_another_board(self):
        """A mutation that survived review 127: the loop without its own call of series_on_this_board (only the gate had the check then)."""
        a = SimpleNamespace(run_dir=Path(tempfile.mkdtemp()), shocked_series_paths=(), sticky=False)
        files = []
        for i in range(4):
            files.append(str(a.run_dir / f'sh{i}.raw'))
            Path(files[-1]).write_bytes(bytes([i]) * 16)
        a.shocked_series_paths = tuple(files)
        shot = cv2.imread(str(HERE / 'fixtures' / 'wo90' / 'shocked' / 'a15b1w3-gate.png'))
        other = shot.copy()
        other[620:1070] = np.roll(shot[620:1070], 90, axis=1)   # every rune one cell to the right: another board
        named = lambda flags, f, series: (flags, {(4, 4): 'Dark'}, [(4, 4)], [])   # noqa: E731
        with patch.object(drag, 'check_series_fresh', lambda *args: None), patch.object(spin_one, 'shocked_with_series', named), patch.object(turn, 'sticky_marks', lambda *args, **kw: ({}, [])):
            with patch.object(drag, 'load_series', lambda paths: [other] * 4):
                with self.assertRaisesRegex(Stop, 'shocked_series_other_board: capture 1 of 4 differs from the reference'):
                    turn.animated_cells(a, shot, [])
            with patch.object(drag, 'load_series', lambda paths: [shot] * 4):
                self.assertEqual(turn.animated_cells(a, shot, []).shocked, [(4, 4)])


class Help(unittest.TestCase):
    def test_the_help_texts_name_the_new_options_and_rules(self):
        spin = (HERE / 'help' / 'spin.txt').read_text(encoding='utf-8')
        turn_text = (HERE / 'help' / 'turn.txt').read_text(encoding='utf-8')
        dragged = (HERE / 'help' / 'drag.txt').read_text(encoding='utf-8')
        for word in ('--sticky', 'sticky_look_unnamed', 'no_solvable_answer_missing', 'locked_runes_cleared'):
            self.assertIn(word, spin, word)
            self.assertIn(word, turn_text, word)
        self.assertIn('--shocked-series', turn_text)
        self.assertIn('FIRST_WAVE_NO= alone', dragged)
        self.assertIn('not a clean rune', dragged)
        script = (HERE / 'spin.sh').read_text(encoding='utf-8')
        self.assertIn('|--sticky)', script)


if __name__ == '__main__':
    unittest.main()
