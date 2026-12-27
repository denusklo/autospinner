"""Work order 44: no-entry sign (no_solvable), lock glow (locked) and GO/END in the fast turn loop.
Fixtures: board crops of arena-t1 r-u1 (8 Water runes with the sign), v2-now (8 locked Wood), b-now (GO, END, skulls).
The Node solver runs for real. No device access."""
from pathlib import Path
import re
import sys
import tempfile
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3]/'phone/tools'))
import marks
import turn
from turn import Stop

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()

SIGN = [(2, 0), (3, 1), (4, 1), (2, 2), (0, 3), (5, 3), (2, 4), (3, 4)]
LOCK = [(0, 0), (3, 0), (0, 1), (3, 1), (1, 2), (4, 2), (5, 3), (4, 4)]


def frame(name):
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = cv2.imread(str(HERE/f'fixtures/marks/{name}-board.png'))
    return out


def put_cell(dst, src, cell, src_cell):
    (x, y), (sx, sy) = cell, src_cell
    dst[620+90*y:710+90*y, 90*x:90*x+90] = src[620+90*sy:710+90*sy, 90*sx:90*sx+90]


def plan(f, extra=(), seconds=60):
    marked = turn.mark_info(f)
    log = Path(tempfile.mkdtemp())/'plan.log'
    path, labels = turn.dry(f, ['--max-path=16', '--beam=300', *extra, *marked['flags']], seconds, log)
    return marked, path, labels, log.read_text(encoding='utf-8-sig')


class Recognise(unittest.TestCase):
    def test_before_and_after_reader_output(self):
        # BEFORE (autospin alone): Fire#, Wood+ and Water^ on these cells. AFTER: the mark and the colour under it.
        a = marks.analyse(frame('r-u1')); self.assertEqual(a.noentry, {c: 'Water' for c in SIGN}); self.assertEqual(a.locked, {})
        b = marks.analyse(frame('v2')); self.assertEqual(b.locked, {c: 'Wood' for c in LOCK}); self.assertEqual(b.noentry, {})
        c = marks.analyse(frame('b-now')); self.assertEqual((c.go, c.end, c.noentry, c.locked), ((5, 4), (3, 2), {}, {}))
        self.assertEqual(marks.base_colour(frame('b-now'), 5, 4, tag=True), 'Heart')
        self.assertEqual(marks.base_colour(frame('b-now'), 3, 2), 'Fire')

    def test_old_frames_are_not_marked(self):
        for name in ('w5', 'w4t'):
            f = frame(name)
            self.assertEqual((marks.find_noentry(f), marks.find_locked(f)), ({}, {}), name)
        board = cv2.imread(str(HERE/'fixtures/arena-t1-board.png'))
        f = np.zeros((1170, 540, 3), np.uint8); f[620:1070] = board
        self.assertEqual((marks.find_noentry(f), marks.find_locked(f)), ({}, {}))

    def test_a_dimmed_screen_is_not_a_no_entry_board(self):
        f = (frame('r-u1') * 0.5).astype(np.uint8)       # a dialog dims every rune
        self.assertEqual(marks.find_noentry(f), {})
        g = frame('w5'); g = (g * 0.55).astype(np.uint8)
        self.assertEqual(marks.find_noentry(g), {})

    def test_base_colour_agrees_with_the_shadow_classifier(self):
        try:
            from rune_data import cells, frame as load
            from train_cell_classifier import DATA, features
            from model_store import rune_path
            model = np.load(rune_path(DATA), allow_pickle=False)
        except Exception as e:     # model files are local
            self.skipTest(str(e))
        shots = HERE.parents[3]/'phone/screenshots/arena-t1'
        if not (shots/'r-u1.png').exists(): self.skipTest('saved frames not present')
        x, base = model['x'], model['base']
        for name, f, want in (('r-u1.png', frame('r-u1'), marks.analyse(frame('r-u1')).noentry),
                              ('v2-now.png', frame('v2'), marks.analyse(frame('v2')).locked)):
            for k, cell in enumerate(cells(load(shots/name, allow_half=True))):
                if (k % 6, k // 6) in want:
                    guess = str(base[int(np.linalg.norm(x - features(cell), axis=1).argmin())])
                    self.assertEqual(guess.lower(), want[k % 6, k // 6].lower(), (name, k))

    def test_a_plain_rune_of_a_locked_colour_and_a_partly_signed_colour(self):
        """Work order 175: the new runes of a locked colour are plain (2026-12-27), so each locked rune is read by itself; before, one plain Wood rune hid the seven locked ones. The sign stays all or none."""
        f = frame('v2'); put_cell(f, frame('r-u1'), (0, 1), (1, 0))      # one plain Wood among glowing Wood
        self.assertEqual(marks.find_locked(f), {c: 'Wood' for c in LOCK if c != (0, 1)})
        g = frame('r-u1'); put_cell(g, frame('w5'), (2, 0), (2, 0))      # plain Water among sign Water
        with self.assertRaisesRegex(Stop, 'no_entry_sign_on_some_runes_only'):
            turn.mark_info(g)


class Planning(unittest.TestCase):
    def test_no_entry_sign_plans_with_the_colour_blocked_in_every_batch(self):
        marked, path, labels, text = plan(frame('r-u1'))
        self.assertEqual(marked['blocked'], ['Water'])
        self.assertIn('--no-solvable=w', marked['flags'])
        self.assertTrue(all(l in turn.NAMES.values() for l in labels))
        self.assertEqual(labels[2], 'Water')       # the reader's Water^/Fire# label is replaced by the colour under the sign
        self.assertEqual(labels[4*6 + 3], 'Water'); self.assertEqual(labels[6 + 4], 'Water')
        self.assertRegex(text, r'NO_SOLVABLE_RESULT=Water:0 ok')
        record = {}
        turn.check_marked_plan(marked, path, labels, text, record)
        self.assertEqual(record['marks']['blocked'], ['Water'])

    def test_a_plan_that_clears_the_blocked_colour_in_the_first_batch_is_refused(self):
        marked, path, labels, text = plan(frame('r-u1'))
        bad = re.sub(r'^\[TOS\] FIRST_WAVE_CLEARED=.*$', '[TOS] FIRST_WAVE_CLEARED=2,0 3,1', text, flags=re.M)
        after = re.search(r'^\[TOS\] BOARD_AFTER_ROW0=.*$', bad, re.M)
        bad = bad.replace(after[0], '[TOS] BOARD_AFTER_ROW0=Fire,Wood,Water,Light,Wood,Heart')
        bad = re.sub(r'^\[TOS\] BOARD_AFTER_ROW1=.*$', '[TOS] BOARD_AFTER_ROW1=Fire,Wood,Fire,Water,Water,Dark', bad, flags=re.M)
        with self.assertRaisesRegex(Stop, 'clears_blocked_colour_in_first_batch'):
            turn.check_marked_plan(marked, path, labels, bad, {})
        with self.assertRaisesRegex(Stop, 'does_not_block'):
            turn.check_marked_plan(marked, path, labels, text.replace('NO_SOLVABLE_RESULT=Water:0 ok', 'NO_SOLVABLE_RESULT=Water:3 MISS'), {})

    def test_the_blocked_colour_is_never_cleared_in_any_batch_by_an_independent_run(self):
        # the old board-token plan (wx) let moved Water clear; here the solver itself is asked for the real result
        marked, path, labels, text = plan(frame('r-u1'))
        self.assertRegex(text, r'NO_SOLVABLE=Water')
        self.assertNotRegex(text, r'ABORT|WARNING')

    def test_locked_wood_is_avoided_and_the_count_is_reported(self):
        marked, path, labels, text = plan(frame('v2'))
        self.assertEqual(marked['locked'], sorted(LOCK))
        self.assertIn('--avoid-clear=g', marked['flags'])
        record = {}
        turn.check_marked_plan(marked, path, labels, text, record)
        self.assertEqual(record['locked_cleared_predicted'], 0)       # this board can be played without clearing Wood
        self.assertEqual(record['marks']['locked'], [f'{x},{y}' for x, y in sorted(LOCK)])
        with self.assertRaisesRegex(Stop, 'does_not_report_locked'):
            turn.check_marked_plan(marked, path, labels, re.sub(r'AVOID_CLEAR_RESULT', 'X', text), {})

    def test_go_and_end_pin_start_and_end_every_turn(self):
        marked, path, labels, text = plan(frame('b-now'))
        self.assertEqual(marked['route'], ((5, 4), (3, 2)))
        self.assertIn('--start=5,4', marked['flags']); self.assertIn('--end=3,2', marked['flags'])
        self.assertEqual((tuple(path[0]), tuple(path[-1])), ((5, 4), (3, 2)))
        turn.check_marked_plan(marked, path, labels, text, {})
        with self.assertRaisesRegex(Stop, 'plan_not_go_to_end'):
            turn.check_marked_plan(marked, [(0, 0)] + path[1:], labels, text, {})
        with self.assertRaisesRegex(Stop, 'plan_not_go_to_end'):
            turn.check_marked_plan(marked, path[:-1] + [(0, 0)], labels, text, {})

    def test_a_flag_set_by_the_plan_and_by_a_mark_is_a_conflict(self):
        with self.assertRaisesRegex(Stop, 'mark_flag_conflict'):
            turn.mark_info(frame('v2'), ['--avoid-clear=g'])

class PreTouch(unittest.TestCase):
    """drag.py side: the real reader flags the cells under the sign or glow; the plan log decides, not a user answer."""
    def run_pre(self, name, text, route):
        import special_cells
        f = frame(name)
        ref = Path(tempfile.mkdtemp()) / 'ref.png'
        cv2.imwrite(str(ref), f)
        pre = special_cells.PreTouch(ref, review=Path(tempfile.mkdtemp()) / 'review', route=route, plan_text=text)
        from unittest.mock import patch
        with patch.object(special_cells, 'noentry_answered', lambda colour, *a, **k: (True, '')):   # work order 127: the answer for the colour under the sign is a check of its own (test_wo127.NoEntryRule); this review folder is empty
            pre.preflight()
            pre.veto(f)

    def raw_plan(self, name, flags):
        f = frame(name)
        marked = turn.mark_info(f)
        log = Path(tempfile.mkdtemp()) / 'plan.log'
        path, _ = turn.dry(f, ['--max-path=16', '--beam=300', *flags, *[x for x in marked['flags'] if x.startswith('--mark-cells')]], 60, log)
        return path, log.read_text(encoding='utf-8-sig')

    def test_reader_flags_the_cells_and_the_plan_makes_the_answer_unnecessary(self):
        import special_cells
        self.assertTrue(special_cells.inspect(frame('r-u1')))          # the reader alone refuses: Fire#, Water^ ...
        path, text = self.raw_plan('r-u1', ['--no-solvable=w'])
        self.run_pre('r-u1', text, path)

    def test_first_batch_only_plan_is_refused_since_work_order_127(self):
        """Owner decision of 2026-12-22 (issue #16): FIRST_WAVE_NO= alone no longer proves the rule of the sign: a group of the blocked colour could form in a later batch."""
        import special_cells
        path, text = self.raw_plan('r-u1', ['--first-wave-no=w'])
        with self.assertRaisesRegex(special_cells.Refused, 'FIRST_WAVE_NO= alone is not enough'):
            self.run_pre('r-u1', text, path)

    def test_a_plan_without_the_rule_is_refused(self):
        import special_cells
        path, text = self.raw_plan('r-u1', [])
        with self.assertRaisesRegex(special_cells.Refused, 'no-entry sign blocks Water'):
            self.run_pre('r-u1', text, path)
        with self.assertRaisesRegex(special_cells.Refused, 'no-entry sign blocks Water'):
            self.run_pre('r-u1', '', path)

    def test_a_plan_that_clears_the_blocked_colour_first_is_refused(self):
        import special_cells
        path, text = self.raw_plan('r-u1', ['--no-solvable=w'])
        bad = re.sub(r'^\[TOS\] FIRST_WAVE_CLEARED=.*$', '[TOS] FIRST_WAVE_CLEARED=2,0', text, flags=re.M)
        bad = re.sub(r'^\[TOS\] BOARD_AFTER_ROW0=.*$', '[TOS] BOARD_AFTER_ROW0=Fire,Wood,Water,Light,Wood,Heart', bad, flags=re.M)
        with self.assertRaisesRegex(special_cells.Refused, 'clears a blocked Water'):
            self.run_pre('r-u1', bad, path)

    def test_locked_wood_needs_the_count_in_the_plan(self):
        import special_cells
        path, text = self.raw_plan('v2', ['--avoid-clear=g'])
        self.run_pre('v2', text, path)
        path, text = self.raw_plan('v2', [])
        with self.assertRaisesRegex(special_cells.Refused, 'Locked runes'):
            self.run_pre('v2', text, path)

    def test_an_unmarked_special_cell_still_needs_an_answer(self):
        import special_cells
        f = frame('r-u1'); put_cell(f, frame('v2'), (1, 0), (0, 1))     # a glowing Wood cell among sign cells: not a lock
        ref = Path(tempfile.mkdtemp()) / 'ref.png'; cv2.imwrite(str(ref), f)
        path, text = self.raw_plan('r-u1', ['--no-solvable=w'])
        pre = special_cells.PreTouch(ref, review=Path(tempfile.mkdtemp()) / 'review', route=path, plan_text=text)
        with self.assertRaises(special_cells.Refused):
            pre.preflight()


class PlanRules(unittest.TestCase):
    def test_skill_text_maps_to_the_rule(self):
        import stage_plan
        names = lambda text: [n for n, _ in stage_plan.rule_for(text)]
        self.assertEqual(names('每回合移動符石前，敵人會鎖定場上的木符石；每消除1粒被鎖定的符石，全隊攻擊力減少20%'), ['locked'])
        self.assertEqual(names('水符石1回合內不能消除'), ['no_solvable'])
        self.assertEqual(names('Water runes cannot be cleared for 1 turn'), ['no_solvable'])
        self.assertEqual(names('指定起點與終點的符石'), ['start_end'])
        self.assertEqual(names('全隊血量減少'), [])        # unknown text: no rule, the agent stops
        self.assertEqual(names('敵人會為場上的符石施加加護'), ['shield'])   # work order 74: the decision for a glass shield comes from the skill text

    def test_arena_template_carries_the_rules_and_old_plans_stay_valid(self):
        import stage_plan
        arena = stage_plan.load(stage_plan.PLANS / 'arena.json')
        self.assertEqual(arena['skill_rules'], stage_plan.DEFAULT_RULES)   # the template carries them (the header of stage_plan.py)
        self.assertEqual([r['rule'] for r in arena['skill_rules']], ['locked', 'no_solvable', 'start_end', 'shield'])   # work order 74: the glass shield (加護) rule
        self.assertNotIn('skill_rules', stage_plan.load(stage_plan.PLANS / 'penance.json'))
        for flag in ('no-solvable', 'avoid-clear', 'avoid-clear-penalty'):
            self.assertIn(flag, stage_plan.FLAGS)


class Gate(unittest.TestCase):
    def board(self):
        board = cv2.imread(str(HERE / 'fixtures' / 'arena-t1-board.png'))
        labels = (HERE / 'fixtures' / 'arena-t1-labels.txt').read_text().split()
        sign = frame('r-u1')[620:1070]
        board[0:90, 180:270] = sign[0:90, 180:270]       # the sign cell (2,0)
        return board, labels

    def test_a_marked_cell_passes_only_when_marks_py_explained_it(self):
        board, labels = self.board()
        gallery = turn.atlas()
        with self.assertRaises(Stop):
            turn.ordinary(board, labels, gallery)
        turn.ordinary(board, labels, gallery, {(2, 0): 'Water'})
        with self.assertRaises(Stop):                    # another odd cell is still refused
            b2 = board.copy()
            b2[90:180, 0:90] = frame('r-u1')[620:1070][0:90, 180:270]
            turn.ordinary(b2, labels, gallery, {(2, 0): 'Water'})


if __name__ == '__main__':
    unittest.main()
