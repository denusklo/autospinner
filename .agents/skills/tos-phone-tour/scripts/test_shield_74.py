"""Work order 74: the glass shield (加護) is ONE state, and the WAVE decides what the plan does with it.

User, 2026-12-12, shown the two example pictures (fixtures review-states blessed.png and shield.png): "the 2 shield are the same"; "it is
definitely resolvable when match with 3"; "some times it depends on the enemy skill on the result of the rune decision (should resolve or
not? if yes resolve all or need to keep one at least? or no should not resolve?)".

(1) One state, stored as `blessed`; the old name `shield` stays a valid stored name and reads as `blessed` (review_queue.LEGACY_STATES,
    canonical_states; known_states.py; the pane form opens an old `shield` answer as blessed).
(2) The decision per wave (`shield-rule`: clear_all, keep_one, keep:N, clear_none): stage_plan.py, turn.py, spin.sh, the solver line
    SHIELD_RESULT and the pre-touch check of special_cells.py. The solver rules are in phone/test-shield-rule-74.js, the plan logs of the
    saved relic boards in test_kinds_62.py (class Blessed).
(3) Shielded runes and no decision: the turn stops BEFORE the first move with `plan_handoff:shield_decision`.

The Node reader is real, no device is touched, the answer store is private. Shielded cells come from the saved crops of real shields
(phone/tools/fixtures/state-kinds/blessed-*.png) pasted into the plain board of fixtures/turn-plain.png.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import board_answers
import known_states
import review_queue as q
import special_cells
import stage_plan
import state_examples
import state_kinds
import status
import turn
import test_kinds_62 as K

KINDS = ROOT / 'phone/tools/fixtures/state-kinds'
ORDINARY = 'normal (no special rule)'
BLESSED_CROPS = sorted(p.name for p in KINDS.glob('blessed-w4b-*.png'))


def plain_frame():
    return turn.embed_board(cv2.imread(str(HERE / 'fixtures/turn-plain.png')))


def with_shields(cells, crops=None, base=None):
    """The plain board with a real shield crop (Dark under the glass) on each of CELLS."""
    frame = (base if base is not None else plain_frame()).copy()
    crops = crops or BLESSED_CROPS
    for i, (x, y) in enumerate(cells):
        crop = cv2.imread(str(KINDS / crops[i % len(crops)]))
        frame[620 + 90 * y:620 + 90 * (y + 1), 90 * x:90 * (x + 1)] = cv2.resize(crop, (90, 90), interpolation=cv2.INTER_AREA)
    return frame


class OneState(unittest.TestCase):
    """(1) shield and blessed are one state; old labels of either name load."""

    def test_canonical_states_read_the_old_name_as_the_one_state(self):
        self.assertEqual(q.canonical_states(['shield']), ['blessed'])
        self.assertEqual(q.canonical_states(['shield', 'briar']), ['blessed', 'briar'])
        self.assertEqual(q.canonical_states(['shield', 'blessed']), ['blessed'])    # both names ticked: one state, no repeat
        self.assertEqual(q.canonical_states(['blessed', 'shield', 'curse']), ['blessed', 'curse'])
        self.assertEqual(q.canonical_states(['normal']), ['normal'])

    def test_both_names_stay_valid_stored_states_and_the_old_one_reads_as_blessed(self):
        self.assertIn('shield', q.STATES); self.assertIn('blessed', q.STATES)
        self.assertEqual(q.legacy_view(['shield'], {}), (['blessed'], {}))
        self.assertEqual(q.legacy_view(['shield', 'briar'], {}), (['blessed', 'briar'], {}))
        self.assertEqual(q.legacy_view(['elf_mark', 'shield'], {}), (['race_mark', 'blessed'], {'race': '妖精類'}))   # the older legacy name still works
        self.assertEqual(q.rune_label('dark', 'shield'), 'dark:shield')       # a stored label is not rewritten
        self.assertEqual(q.state_names('shield;briar'), ['shield', 'briar'])

    def test_title_and_hint_use_the_words_of_the_user(self):
        title = state_examples.STATE_TITLES['blessed']
        self.assertEqual(title, 'Glass shield (加護)')
        hint = state_examples.STATE_HINTS['blessed']
        for words in ('the 2 shield are the same', 'definitely resolvable when match with 3', 'depends on the enemy skill',
                      'resolve all of them', 'keep at least one', 'resolve none'):
            self.assertIn(words, hint)
        old = state_examples.STATE_HINTS['shield']
        self.assertIn('Old label', old); self.assertIn('blessed', old)
        self.assertEqual(state_examples.LEGACY_EXAMPLE['shield'], 'blessed')   # an old shield example shows under Glass shield

    def test_the_form_describes_both_names_and_offers_the_one(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)   # work order 106 (issue #74)
        info = state_examples.describe(folder / 'review')
        self.assertEqual(info['blessed']['title'], 'Glass shield (加護)')
        self.assertIn('shield', info)   # still describable (the review page lists every stored name)
        text = (ROOT / '.pi/extensions/ask-user/form.js').read_text(encoding='utf-8')
        self.assertIn("x !== 'elf_mark' && x !== 'shield'", text)   # the pane form does not offer the old name
        self.assertIn("x === 'shield' ? 'blessed' : x", text)       # and opens an old answer as blessed

    def test_old_labels_of_both_names_load_as_one_state(self):
        """An answer under `shield` and one under `blessed` are one state with one handling; different handling conflicts."""
        class Store(K.Answers):
            def runTest(self): pass
        store = Store(); store.setUp(); self.addCleanup(store.doCleanups)
        store.answer('shield', 'dark', ORDINARY, 'blessed-w4b-31.png')
        rules = known_states.KnownStates(store.review)
        self.assertEqual(rules.kind_handling('blessed'), (ORDINARY, ''))
        self.assertEqual(len(rules.exemplars('blessed')), 1)
        self.assertEqual(rules.lookup('dark', 'shield').reason, rules.lookup('dark', 'blessed').reason)
        store.answer('blessed', 'dark', ORDINARY, 'blessed-w4b-20.png')
        rules = known_states.KnownStates(store.review)
        self.assertEqual(rules.kind_handling('blessed'), (ORDINARY, ''))
        self.assertEqual(len(rules.exemplars('blessed')), 2)
        store.answer('shield', 'dark', 'must clear', 'blessed-w4b-12.png')
        handling, reason = known_states.KnownStates(store.review).kind_handling('blessed')
        self.assertIsNone(handling); self.assertIn('different handling', reason)

    def test_the_kind_recogniser_has_one_kind_for_the_glass_shield(self):
        self.assertIn('blessed', state_kinds.KINDS)
        self.assertNotIn('shield', state_kinds.KINDS)
        seen = state_kinds.recognise(with_shields([(2, 2), (4, 0)]))
        self.assertEqual(sorted(special_cells.shield_seen(seen)), [(2, 2), (4, 0)])
        self.assertEqual(special_cells.shield_seen(state_kinds.recognise(plain_frame())), set())


class PlanField(unittest.TestCase):
    """(2) the decision of a wave is a plan field."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'edited.json'
        self.data = stage_plan.load(stage_plan.PLANS / 'momoyama.json')

    def invalid(self):
        self.path.write_text(json.dumps(self.data), encoding='utf-8')
        with self.assertRaises(ValueError):
            stage_plan.load(self.path)

    def test_every_rule_is_valid_in_the_solver_block_of_a_wave(self):
        for rule in ('clear_all', 'keep_one', 'keep:1', 'keep:9', 'clear_none'):
            with self.subTest(rule):
                self.data['waves'][0]['solver'] = {'shield-rule': rule}
                self.path.write_text(json.dumps(self.data), encoding='utf-8')
                self.assertEqual(stage_plan.load(self.path)['waves'][0]['solver']['shield-rule'], rule)

    def test_other_texts_are_refused(self):
        for rule in ('', 'all', 'keep', 'keep:0', 'keep:10', 'keep 2', 'clear', 'CLEAR_ALL', 'clear_all --dry', 3, None):
            with self.subTest(rule):
                self.data['waves'][0]['solver'] = {'shield-rule': rule}
                self.invalid()

    def test_a_plan_default_is_refused_the_enemy_skill_of_one_wave_decides(self):
        self.data['defaults'] = {'shield-rule': 'clear_all'}
        self.invalid()

    def test_the_rule_for_a_skill_text_with_the_word_says_where_the_decision_goes(self):
        found = stage_plan.rule_for('敵人會為場上的符石施加加護')
        self.assertEqual([n for n, _ in found], ['shield'])
        self.assertIn('shield-rule', found[0][1]); self.assertIn('plan_handoff:shield_decision', found[0][1])
        arena = stage_plan.load(stage_plan.PLANS / 'arena.json')
        self.assertIn('shield', [r['rule'] for r in arena['skill_rules']])

    def test_the_earlier_answer_of_the_relic_run_stays_the_decision_of_that_wave(self):
        """The user's answer for wave 4 bar 2 of the 多重分裂 run (the eight 加護 Dark runes after the Pandora active were cleared, plan `--clear-all d`)
        is the decision of THAT wave: clear_all. No stage plan file exists for that run, so it is written in the facts and the saved plan logs
        of its two boards (fixtures/kinds-62/w6-clear_all-plan.log, w7-clear_all-plan.log) carry it."""
        states = (ROOT / 'docs/game/rune-states.md').read_text(encoding='utf-8')
        self.assertIn('wave 4 bar 2', states); self.assertIn('--shield-rule=clear_all', states)
        for name in ('w6', 'w7'):
            text = (HERE / f'fixtures/kinds-62/{name}-clear_all-plan.log').read_text(encoding='utf-8')
            self.assertIn('SHIELD_RESULT=cleared 8 of 8 (first batch 8); rule clear_all ok', text)

    def test_the_schema_file_has_the_field(self):
        schema = json.loads((stage_plan.PLANS / 'schema/stage-plan.json').read_bytes())
        self.assertIn('shield-rule', schema['properties']['defaults']['properties'])
        self.assertIn('shield', schema['properties']['skill_rules']['items']['properties']['rule']['enum'])

    @unittest.skipUnless(shutil.which('bash'), 'no bash')
    def test_spin_sh_checks_the_value_before_it_looks_for_a_device(self):
        tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, tmp, True)
        def run(value):
            env = dict(os.environ, TOS_SERIAL='none')
            return subprocess.run([shutil.which('bash'), str(HERE / 'spin.sh'), str(tmp), 'shield-test', f'--shield-rule={value}', '--dry'],
                                  capture_output=True, text=True, env=env, timeout=60)
        for bad in ('all', 'keep', 'keep:0', 'KEEP_ONE', 'clear_all;x'):
            r = run(bad)
            self.assertIn('Invalid value for --shield-rule', r.stdout + r.stderr, bad)
        for good in ('clear_all', 'keep_one', 'keep:3', 'clear_none'):
            r = run(good)
            self.assertNotIn('Invalid value for --shield-rule', r.stdout + r.stderr, good)
            self.assertNotIn('Unsupported spin option', r.stdout + r.stderr, good)


class TurnSide(K.Answers):
    """turn.py / spin_one.py: the shield marks for the solver and the decision of the wave."""

    ANSWER = [('blessed', 'dark', ORDINARY, 'blessed-w4b-20.png')]

    def marks(self, frame):
        with patch.object(board_answers, 'review_dir', lambda review=None: self.review):
            return turn.shield_marks(frame)

    def test_without_the_answer_nothing_is_passed_and_the_line_asks(self):
        marks, lines = self.marks(with_shields([(2, 2)]))
        self.assertEqual(marks, {})
        self.assertEqual(len(lines), 1)
        self.assertIn('not passed to the solver', lines[0]); self.assertIn('no user answer for the state blessed', lines[0])

    def test_with_the_answer_the_cells_are_passed_with_the_colour_under_the_shield_and_an_at_sign(self):
        self.answer(*self.ANSWER[0])
        marks, lines = self.marks(with_shields([(2, 2), (4, 0)]))
        self.assertEqual(marks, {(2, 2): 'd@', (4, 0): 'd@'})
        self.assertEqual(len(lines), 2)
        self.assertIn('glass shield', lines[0]); self.assertIn('decision of the wave', lines[0])

    def test_an_old_shield_answer_opens_the_same_gate(self):
        self.answer('shield', 'dark', ORDINARY, 'blessed-w4b-31.png')
        marks, _ = self.marks(with_shields([(2, 2)]))
        self.assertEqual(marks, {(2, 2): 'd@'})

    def test_another_handling_passes_nothing(self):
        self.answer('blessed', 'dark', 'do not touch', 'blessed-w4b-20.png')
        marks, lines = self.marks(with_shields([(2, 2)]))
        self.assertEqual(marks, {})
        self.assertIn('the user answered the handling "do not touch"', lines[0])

    def test_a_plain_board_gives_nothing(self):
        self.assertEqual(self.marks(plain_frame()), ({}, []))

    def test_no_decision_stops_with_plan_handoff_and_says_what_to_read(self):
        shields = {(2, 2): 'd@', (4, 0): 'd@'}
        with self.assertRaises(turn.Stop) as caught:
            turn.require_shield_decision(shields, ['--first-combos=5+'])
        text = str(caught.exception)
        self.assertTrue(text.startswith('plan_handoff:shield_decision: shielded runes at 4,0 2,2.'), text)
        for words in ('Read the enemy skill text', 'clear_all', 'keep_one', 'keep:N', 'clear_none', 'never a default'):
            self.assertIn(words, text)
        turn.require_shield_decision(shields, ['--shield-rule=clear_none'])        # a decision: no stop
        turn.require_shield_decision({}, [])                                       # no shield: nothing to decide

    def test_merge_mark_cells_passes_the_shield_mark_and_keeps_it_out_of_the_enhanced_list(self):
        flags = turn.merge_mark_cells(['--first-wave-have-enhanced=w'], {(2, 2): 'd@', (0, 4): 'h'})
        self.assertEqual(flags, ['--first-wave-have-enhanced=w', '--mark-cells=0,4:h+2,2:d@', '--enhanced-cell=0,4'])
        self.assertEqual(turn.merge_mark_cells(['--x'], {(2, 2): 'd@'}), ['--x', '--mark-cells=2,2:d@'])

    def test_parse_plan_reads_a_plus_label_only_at_a_shield_mark(self):
        rows = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(('Dark+' if (x, y) == (2, 2) else 'Water') for x in range(6)) for y in range(5))
        text = rows + '\n[TOS] PATH=0,0 1,0\n[TOS] DRY_RUN=1 (no touch sent)\n'
        path, labels = turn.parse_plan(0, text, shielded=[(2, 2)])
        self.assertEqual(labels[2 * 6 + 2], 'Dark')
        with self.assertRaises(turn.Stop):
            turn.parse_plan(0, text)                 # nothing passed: a `+` stays an unknown label
        with self.assertRaises(turn.Stop):
            turn.parse_plan(0, text, shielded=[(3, 3)])   # another cell: still unknown

    def plan(self, frame, flags, cells=((2, 2), (4, 0))):
        marks = {c: 'd@' for c in cells}
        log = Path(self.data) / 'plan.log'
        log.unlink(missing_ok=True)
        path, labels = turn.dry(frame, turn.solver_flags(flags, 30, 30, False, marks), 90, log, shielded=set(marks))
        return path, labels, log.read_text(encoding='utf-8-sig')

    def test_the_three_decisions_plan_and_pass_the_gate_on_a_real_frame(self):
        frame = with_shields([(2, 2), (4, 0)])
        self.answer(*self.ANSWER[0])
        for rule in ('clear_all', 'keep_one', 'clear_none'):
            with self.subTest(rule):
                path, labels, text = self.plan(frame, [f'--shield-rule={rule}', '--max-path=14', '--beam=200'])
                self.assertEqual(len(labels), 30)
                self.assertRegex(text, rf'(?m)^\[TOS\] SHIELD_RESULT=cleared \d+ of 2 \(first batch \d+\); rule {rule} ok')
                notes = special_cells.shield_gate(frame, path, text, review=self.review)
                self.assertEqual(len(notes), 1)
                self.assertIn(f'rule {rule}', notes[0])
                self.assertIn('MARK_CELLS=2,2:d@ 4,0:d@', text)

    def test_one_shielded_rune_and_keep_one_leaves_it_standing(self):
        frame = with_shields([(2, 2)])
        self.answer(*self.ANSWER[0])
        path, labels, text = self.plan(frame, ['--shield-rule=keep_one', '--max-path=14', '--beam=200'], cells=((2, 2),))
        self.assertRegex(text, r'(?m)^\[TOS\] SHIELD_RESULT=cleared 0 of 1 \(first batch 0\); rule keep_one ok')
        self.assertEqual(len(special_cells.shield_gate(frame, path, text, review=self.review)), 1)

    def test_the_gate_refuses_a_plan_without_a_decision(self):
        frame = with_shields([(2, 2)])
        self.answer(*self.ANSWER[0])
        marks = {(2, 2): 'd@'}
        log = Path(self.data) / 'plan.log'
        path, _ = turn.dry(frame, turn.solver_flags(['--max-path=14', '--beam=200'], 30, 30, False, marks), 90, log, shielded=set(marks))
        text = log.read_text(encoding='utf-8-sig')
        self.assertRegex(text, r'rule floor ok')       # the solver itself says that the old floor is no decision
        with self.assertRaises(special_cells.Refused) as caught:
            special_cells.shield_gate(frame, path, text, review=self.review)
        self.assertIn('which is no decision of the wave', str(caught.exception))
        with self.assertRaises(special_cells.Refused) as caught:
            special_cells.shield_gate(frame, path, '[TOS] DRY_RUN=1\n', review=self.review)
        self.assertIn('no SHIELD_RESULT line', str(caught.exception)); self.assertIn('clear_none', str(caught.exception))

    def test_the_solver_refuses_a_rule_it_cannot_meet_and_the_turn_stops(self):
        """keep:3 with two shielded runes: ABORT before any search, parse_plan stops (solver_refused)."""
        frame = with_shields([(2, 2), (4, 0)])
        marks = {(2, 2): 'd@', (4, 0): 'd@'}
        log = Path(self.data) / 'plan.log'
        with self.assertRaises(turn.Stop) as caught:
            turn.dry(frame, turn.solver_flags(['--shield-rule=keep:3', '--max-path=14'], 30, 30, False, marks), 90, log, shielded=set(marks))
        self.assertIn('solver_refused', str(caught.exception)); self.assertIn('shield-rule-keep-impossible', str(caught.exception))

    def test_the_fast_loop_stops_without_the_answer_and_plans_with_it(self):
        """inspect_cells (post-release read): the same cell is an unknown cell without the answer, a shield mark with it."""
        frame = with_shields([(2, 2)])
        gallery = turn.atlas()
        with patch.object(board_answers, 'review_dir', lambda review=None: self.review), patch.object(turn, 'enhanced_marks', lambda f: ({}, [])):
            with self.assertRaises(turn.Stop):
                turn.inspect_cells(frame, gallery, 60)
            self.answer(*self.ANSWER[0])
            labels = turn.inspect_cells(frame, gallery, 60)
        self.assertEqual(labels[2 * 6 + 2], 'Dark')

    def test_status_names_the_shield_cell(self):
        board, marks = status.read_board(with_shields([(2, 2)]))
        self.assertIn('shield@2,2', board); self.assertIsNone(marks)
        self.assertEqual(status.read_board(plain_frame()), ('ordinary', None))


class Docs(unittest.TestCase):
    def test_the_documents_name_the_decision_and_the_one_state(self):
        states = (ROOT / 'docs/game/rune-states.md').read_text(encoding='utf-8')
        self.assertIn('the 2 shield are the same', states)
        self.assertIn('clear_all', states); self.assertIn('keep_one', states); self.assertIn('clear_none', states)
        backlog = (ROOT / 'docs/game/backlog.md').read_text(encoding='utf-8')
        self.assertNotIn('One state or two for `shield` and `blessed`', backlog)
        for name in ('spin.txt', 'turn.txt'):
            text = (HERE / 'help' / name).read_text(encoding='utf-8')
            self.assertIn('plan_handoff:shield_decision' if name == 'turn.txt' else 'GLASS SHIELD', text)


if __name__ == '__main__':
    unittest.main()
