"""Work order 127 round 2 (review 127, Medium 2): the kinds of board that no live wave has proven (first_live.py), through the HTTP interface of the bridge. No recordings, no device, no adb.

The boards are the fixtures of the tools (fixtures/wo127 and fixtures/marks: 450x540, no HUD) on the grey picture of test_bridge.py; the planner, the gate and the wave rules are the real ones.
  Planned   each kind of HELD plans in preview with its mark and the user gets a GO; in auto-wave the same plan stops auto and gets no GO. Work order 174: a kind of PROVEN has no mark and gets the
            GO in auto-wave too, and each other stop is there as before. An ordinary board is not marked. The boards: the recorded board with the sign, and for the three other kinds the gallery
            board of the bridge tests with the recorded special cells in it (the plain cells of a recorded board need the local cell model; the gallery cells do not)
  Recorded  the three whole recorded boards (lock glow, sticky, GO/END on glass) plan, the two kinds of HELD with their mark: 3 tests, they skip without the local cell model (TOS_CELLS_DATA)
  Texts     what reaches the app never tells the user to run an option that the app cannot set (`--sticky`, `--shocked-series`)
  Kinds     first_live.kinds on made-up plans (the series path cannot come over HTTP), and the list itself
  Sparks    issue #185: a spark of a locked rune over the rune beside it: one more picture for this plan, and a mark that stays is refused
  Proofs    work order 174: no entry leaves HELD without a row in PROVEN, and the live moves of each row (golden/live-proofs.json) played again with a replay that has no code of the tools
"""
import itertools
import json
import os
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as tb  # noqa: E402  (the service, the app and the frames of the bridge tests)
import core  # noqa: E402
import cv2  # noqa: E402
import defender_list  # noqa: E402
import enhanced  # noqa: E402
import first_live  # noqa: E402
import phone_texts  # noqa: E402
import replay_session  # noqa: E402
import rules  # noqa: E402
import spin_one  # noqa: E402
import turn  # noqa: E402
import turned_runes  # noqa: E402

FIX = tb.FIX
SHOTS = replay_session.data_root()
LETTER = dict(Light='l', Wood='g', Heart='h', Fire='f', Water='w', Dark='d')
DATA = Path(os.environ.get('TOS_CELLS_DATA') or enhanced.DATA)
recorded_runs = unittest.skipUnless(all((SHOTS / name).is_dir() for name in ('op-20261227', 'op-20261228')), 'the recordings of the main folder are not on this machine')
model = unittest.skipUnless((DATA / 'models/ACTIVE').is_file() or (DATA / 'model.npz').is_file(), 'no cell model (set TOS_CELLS_DATA)')
NAMES = ('lock_spark', 'sticky', 'shocked_series', 'shocked_cell', 'two_match', 'two_match_first', 'two_match_later', 'turned_runes', 'turned_number', 'turned_start',
         'rune_count', 'enhanced_runes', 'type_runes', 'equal_groups', 'most_combos', 'owner_cells')   # HELD. The five before the last one: work order 179, test_shield_rows.py. `t_shape`, `plus_shape`: work order 177, test_shape_row.py. The last one: work order 161, test_board_service.py; the three `turned_`: work order 173, test_turned.py
GONE = ('no_entry_sign', 'glass_under_go_end', 'l_shield', 'grid', 'lock_glow', 't_shape', 'plus_shape')   # PROVEN (work order 174; the last three: 2026-12-28). The two rules L shapes and green grid play in auto-wave in test_bridge.py and test_grid.py
LOCKED = [(0, 0), (3, 0), (0, 1), (3, 1), (1, 2), (4, 2), (5, 3), (4, 4)]   # the eight locked Wood runes of fixtures/marks/v2
# kind -> (the recorded board, the flags of the wave, the special cells of the recorded board). The glass board needs the shield decision of its wave, as in spin.sh; the sticky cells in the
# gallery board leave no plan of 5 first combos in the 20,000 states of these tests, so its wave has the combo policy off.
RECORDED = {
    'no_entry_sign': (FIX / 'wo127' / 'slash-p2a-board.png', {}, None),
    'lock_glow': (FIX / 'marks' / 'v2-board.png', {}, LOCKED),
    'sticky': (FIX / 'wo127' / 'sticky-relic-board.png', {'--combo-policy': 'off'}, [(2, 3), (1, 4)]),
    'glass_under_go_end': (FIX / 'wo127' / 'glass-cd399-board.png', {'--shield-rule': 'keep_one'}, [(3, 4), (5, 3), (4, 1)]),   # the GO cell, the END cell, a third glass rune
}


def recorded(name):
    return cv2.imread(str(RECORDED[name][0]))


def board(name):
    """The board of a kind that needs no local data: the recorded board itself (the sign), or the gallery board with the special cells of the recorded board at their places. The lock glow
    must be on every Wood rune of a board: the two Wood runes of the gallery board get the picture of a locked one too."""
    source, cells = recorded(name), RECORDED[name][2]
    if cells is None:
        return source
    out = tb.PLAIN.copy()
    wood = [(i % 6, i // 6) for i, letter in enumerate(turn.PLAIN) if letter == 'g'] if name == 'lock_glow' else []
    for (x, y), (sx, sy) in [*zip(cells, cells), *zip(wood, cells)]:
        out[90 * y:90 * y + 90, 90 * x:90 * x + 90] = source[90 * sy:90 * sy + 90, 90 * sx:90 * sx + 90]
    return out


class Planned(tb.Http):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.service.bridge.speeds['wide'] = (('--search-ms=0', '--search-states=100000'), None)   # the search of a shocked cell finds no plan in the 20,000 states of the other tests

    def kind(self, name):
        """Preview: the plan has the mark and the user gets a GO. Auto-wave: the same board stops auto for this turn and no GO goes out. Work order 159: with Enemy read OFF the hold is the same,
        and no word about the icon is necessary to get there."""
        picture, flags = board(name), RECORDED[name][1]
        self.app.start(mode='preview', flags=flags)
        plan = self.app.plan(tb.frame(picture))
        self.assertIn('plan', plan, plan)
        self.assertEqual((plan['first_live_kind'], plan['auto']), (name, None), plan)
        self.assertTrue(plan['warnings'][0].startswith(f'first live use ({name}): '), plan['warnings'])
        self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.frame(picture))['go'])   # preview: the user tapped Go
        self.app.start(mode='auto-wave', flags=flags, enemy_read=False)
        off = self.app.plan(tb.frame(picture))
        self.assertIn('plan', off, off)
        self.assertEqual(self.app.confirm(off['plan'], lambda: tb.frame(picture))['refused']['code'], 'auto_stopped')
        self.app.start(mode='auto-wave', flags=flags)
        self.app.post('session/wave', dict(step='same', icon_read=plan['enemy_icon']))
        held = self.app.plan(tb.frame(picture))
        self.assertIn('plan', held, held)
        self.assertEqual([(k, off[k]) for k in ('first_live_kind', 'auto', 'warnings', 'path')], [(k, held[k]) for k in ('first_live_kind', 'auto', 'warnings', 'path')])
        self.assertEqual(held['first_live_kind'], name)
        self.assertFalse(held['auto']['may_continue'])
        self.assertTrue(held['auto']['reason'].startswith(f'first_live_kind: {name}: '), held['auto'])
        self.assertEqual(rules.pc_only(held['auto']['reason'] + ' '.join(held['warnings'])), [])
        answer = self.app.confirm(held['plan'], lambda: tb.frame(picture))   # an app that asks for a GO all the same gets none
        self.assertEqual((answer['go'], answer['refused']['code']), (False, 'auto_stopped'), answer)
        self.assertEqual(self.app.plan(tb.frame(picture))['refused']['code'], 'auto_stopped')
        log = (self.session.folder / 'actions.log').read_text(encoding='utf-8')
        self.assertIn(f'first_live_kind: {name} | auto-wave holds this turn', log)
        self.assertNotIn('GO given to the app', log)
        return held

    def goes(self, name):
        """Work order 174: a kind with a live proof has no mark in preview, and in auto-wave its plan gets the GO, with Enemy read ON and OFF. Each other stop of auto-wave is there as before."""
        picture, flags = board(name), RECORDED[name][1]
        self.app.start(mode='preview', flags=flags)
        plan = self.app.plan(tb.frame(picture))
        self.assertIn('plan', plan, plan)
        self.assertEqual(('first_live_kind' in plan, [w for w in plan['warnings'] if 'first live' in w]), (False, []), plan)
        word = dict(icon_read=plan['enemy_icon'])
        self.app.start(mode='auto-wave', flags=flags)   # Enemy read ON: the question about the icon comes first, and only the word of the user ends it
        self.assertEqual(self.app.plan(tb.frame(picture))['refused']['code'], 'enemy_rule')
        for fields, said, live, go in (({}, word, picture, True), (dict(enemy_read=False), {}, picture, True), (dict(enemy_read=False), {}, tb.PLAIN, False)):   # the last one: another board before the touch
            with self.subTest(name, go=go, **fields):
                self.app.start(mode='auto-wave', flags=flags, **fields)
                self.app.post('session/wave', dict(step='same', **said))
                auto = self.app.plan(tb.frame(picture))
                self.assertEqual((auto.get('auto'), 'first_live_kind' in auto, auto.get('path')), (dict(may_continue=True, reason=None), False, plan['path']), auto)
                answer = self.app.confirm(auto['plan'], lambda: tb.frame(live))   # noqa: B023  (called at once)
                self.assertEqual((answer['go'], answer.get('refused', {}).get('code'), answer['auto'].get('code')), (go, None if go else 'board_changed', None if go else 'board_changed'), answer)
                if not go:
                    self.assertEqual(self.app.plan(tb.frame(picture))['refused']['code'], 'auto_stopped')
                log = (self.session.folder / 'actions.log').read_text(encoding='utf-8')
                self.assertEqual(('first_live_kind' in log, 'GO given to the app' in log), (False, go))

    def test_a_no_entry_sign_board(self):
        self.goes('no_entry_sign')

    def test_a_lock_glow_board(self):
        self.goes('lock_glow')

    def test_a_go_or_end_mark_on_a_glass_rune(self):
        self.goes('glass_under_go_end')

    def test_a_sticky_board_and_the_way_back_to_a_go(self):
        icon = self.kind('sticky')['enemy_icon']
        picture = board('sticky')
        again = self.app.plan(tb.frame(picture), wave_step=dict(step='same', icon_read=icon))   # the user looked, auto-wave again: the same kind is held again
        self.assertEqual((again['first_live_kind'], again['auto']['may_continue']), ('sticky', False), again)
        plan = self.app.plan(tb.frame(picture), wave_step=dict(step='same', mode='preview'))   # the way that the reason names: preview, and the user taps Go
        self.assertEqual((plan['first_live_kind'], plan['auto']), ('sticky', None), plan)
        answer = self.app.confirm(plan['plan'], lambda: tb.frame(picture))
        self.assertTrue(answer['go'], answer)
        self.assertFalse({'2,3', '1,4'} & set(answer['path']))   # the route keeps out of the two sticky cells

    def test_a_new_answer_file_before_the_confirm_keeps_the_declared_sticky_cells(self):
        """Work order 138, point 8 (review 127 round 2, new issue 4): a confirm judges the planning frame again when an answer file changed since the plan. spin_one.run has ended by then and has
        cleared special_cells.STICKY_DECLARED, so the new check did not know the sticky cells of the plan. They go with the kept call now, as the outline decision does."""
        special, store = tb.seam.special_cells, self.bridge.seam.answers
        picture, flags = board('sticky'), RECORDED['sticky'][1]
        seen, real, files = [], special.PreTouch._sticky, store.files
        changed = lambda review: dict(files(review), **{'a new answer file': (1, 1)})   # noqa: E731  (what answers.Store sees after the user answered a question: one more file)

        def confirm(plan, shot, new_file):
            del seen[:]
            with patch.object(special.PreTouch, '_sticky', lambda pre, frame: seen.append(sorted(pre.sticky)) or real(pre, frame)), patch.object(store, 'files', changed if new_file else files):
                return self.app.confirm(plan['plan'], shot)
        for new_file in (False, True):
            self.app.start(mode='preview', flags=flags)
            plan = self.app.plan(tb.frame(picture))
            self.assertEqual(plan.get('first_live_kind'), 'sticky', plan)
            self.assertEqual(sorted(self.session.plan['call']['sticky']), [(1, 4), (2, 3)])
            self.assertIsNone(special.STICKY_DECLARED)   # of the move of spin_one.run, which has ended
            made = self.session.plan['call']['kept']['pre']
            answer = confirm(plan, lambda: tb.frame(picture), new_file)
            self.assertTrue(answer['go'], answer)
            self.assertEqual(self.bridge.seam.kept is not None, new_file)   # a changed file: the planning frame was judged again, by a new check
            self.assertIsNot(self.bridge.seam.kept and self.bridge.seam.kept['pre'], made)
            self.assertTrue((seen or not new_file) and all(cells == [(1, 4), (2, 3)] for cells in seen), seen)   # every sticky check of this confirm knew the two cells (the same pixels and no new file: the answer of the plan is used again)
            self.assertFalse({'2,3', '1,4'} & set(answer['path']))
            self.assertIsNone(special.STICKY_DECLARED)   # and they do not stay for the next plan
        self.app.start(mode='preview', flags=flags)   # negative: the new check really judges the kept cells on the live frame. A declared cell without the glow is refused (before this order: a GO, the check knew no cell)
        plan = self.app.plan(tb.frame(picture))
        self.session.plan['call']['sticky'][0, 0] = 'Fire'
        answer = confirm(plan, lambda: tb.frame(picture), True)
        self.assertEqual(answer['go'], False, answer)
        self.assertIn('Declared sticky but no glow haze', answer['refused']['text'])
        self.assertIn([(0, 0), (1, 4), (2, 3)], seen)
        self.app.start(mode='preview')   # negative: an ordinary plan after it has no sticky cell, with a changed answer file too
        plan = self.app.plan(tb.frame())
        self.assertIsNone(self.session.plan['call']['sticky'])
        self.assertTrue(confirm(plan, lambda: tb.frame(), True)['go'])
        self.assertTrue(seen and all(cells == [] for cells in seen), seen)

    def test_a_shield_decision_names_the_rules_that_a_wave_step_takes(self):
        """Work order 138, point 3: the refusal `shield_decision` carries the shield rules that the flags permit, each as the flags of a wave step and with its words for the phone."""
        picture = board('glass_under_go_end')
        for mode, fields in (('preview', {}), ('auto-wave', {}), ('preview', dict(enemy_read=False)), ('auto-wave', dict(enemy_read=False))):   # work order 159: Enemy read OFF asks it too
            self.app.start(mode=mode, **fields)
            answer = self.app.plan(tb.frame(picture))
            refused = answer['refused']
            self.assertEqual(refused['code'], 'shield_decision', refused)
            self.assertIn('shielded runes at 4,1 5,3 3,4.', refused['text'])
            self.assertEqual([c['flags'] for c in refused['choices']], [{'--shield-rule': v} for v in ('clear_all', 'keep_one', 'keep:2', 'clear_none')])   # three shielded runes: keep:3 is clear_none
            self.assertTrue(all(len(c['phone']) <= 90 and set(c) == {'flags', 'phone'} for c in refused['choices']))
            self.assertNotIn('search', answer)
        self.app.start(mode='preview')
        choices = self.app.plan(tb.frame(picture))['refused']['choices']
        for choice in choices:   # each choice is a rule of the wave: the service asks no second time
            answer = self.app.plan(tb.frame(picture), wave_step=dict(step='same', flags=choice['flags']))
            self.assertNotEqual((answer.get('refused') or {}).get('code'), 'shield_decision', (choice, answer))
            self.assertEqual(self.session.flags, choice['flags'])
        with self.assertRaisesRegex(ValueError, '^400 .*--shield-rule'):   # negative: what is not a choice is refused as before
            self.app.post('session/wave', dict(step='same', flags={'--shield-rule': 'keep:0'}))
        self.assertNotIn('choices', self.app.plan(tb.frame(tb.PLAIN), wave_step=dict(step='same', flags={}), exclude=['0' * 16])['refused'])   # another refusal has no choices

    def test_a_named_shocked_cell_is_marked_in_preview(self):
        picture = cv2.imread(str(FIX / 'wo127' / 'shocked-a15b1w3-gate-board.png'))
        self.app.start(mode='preview', speed='wide')
        plan = self.app.plan(tb.frame(picture), flags={'--dissolve-later': '4,4', '--first-wave-no': 'd'})
        self.assertEqual(plan.get('first_live_kind'), 'shocked_cell', plan)
        with self.assertRaisesRegex(ValueError, '^400 .*names cells of one board'):   # and it cannot come in auto-wave at all
            self.app.start(mode='auto-wave', flags={'--dissolve-later': '4,4', '--first-wave-no': 'd'})

    def test_an_ordinary_board_is_not_marked(self):
        self.app.start(mode='preview')
        plan = self.app.plan(tb.frame())
        self.assertIn('plan', plan, plan)
        self.assertNotIn('first_live_kind', plan)
        self.assertFalse([w for w in plan['warnings'] if 'first live' in w])
        self.assertIsNone(self.session.stop)
        self.auto()
        plan = self.app.plan(tb.raw(tb.filled(80)))
        self.assertNotIn('first_live_kind', plan)
        self.assertEqual(plan['auto'], dict(may_continue=True, reason=None))
        self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.raw(tb.filled(80)))['go'])
        self.assertNotIn('first_live_kind', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))


@model
class Recorded(tb.Http):
    """The whole recorded boards of the three kinds whose plain cells need the local cell model."""
    def kind(self, name):
        self.app.start(mode='preview', flags={k: v for k, v in RECORDED[name][1].items() if k != '--combo-policy'})
        plan = self.app.plan(tb.frame(recorded(name)))
        self.assertEqual(plan.get('first_live_kind'), None if name in GONE else name, plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.frame(recorded(name)))['go'])

    def test_the_recorded_lock_glow_board(self):
        self.kind('lock_glow')

    def test_the_recorded_sticky_board(self):
        self.kind('sticky')

    def test_the_recorded_glass_board(self):
        self.kind('glass_under_go_end')


class Sparks(tb.Http):
    """Issue #185: the light of a locked rune sparkles, and now and then a spark lies over the rune beside it (1 of 13 recorded pictures of one still board, 2026-12-27). The tools do not know such a rune.
    golden/spark-beside-lock.png is that rune, a Heart of 90x90 pixels. The Heart 3,4 of the board stands beside the locked rune 4,4, and no locked rune touches 5,0."""
    def picture(self, *cells, of='lock_glow', **look):
        out = board(of) if of else tb.PLAIN.copy()
        for x, y in cells:
            out[90 * y:90 * y + 90, 90 * x:90 * x + 90] = cv2.imread(str(HERE / 'golden' / 'spark-beside-lock.png'))
        return tb.frame(out, **look)

    def refused(self, answer, *cells, text=phone_texts.LATER['unknown_closed']):
        """TEXT: beside a locked rune he cannot set this one, so the text does not send him to the board pane (issue #153)."""
        self.assertEqual((answer['refused']['code'], answer['refused']['cells'], answer['refused']['phone']), ('unknown_rune', list(cells), text), answer)

    def test_one_more_picture(self):
        for mode in ('preview', 'auto-wave'):
            with self.subTest(mode):
                self.app.start(mode=mode, **({} if mode == 'preview' else dict(enemy_read=False)))
                answer = self.app.plan(self.picture((3, 4)))
                self.assertEqual(answer.get('need'), dict(frames=2, gap_ms=400, code='lock_sparkle', phone=tb.wave_look.AGAIN['lock_sparkle'][2], why='unknown_or_special_cell:3,4'), answer)
                self.assertEqual(answer['auto'], None if mode == 'preview' else dict(may_continue=True, reason=None))
                plan = self.app.plan(self.picture(), self.picture())
                self.assertEqual((plan.get('first_live_kind'), len(plan.get('path', ())) > 1), ('lock_spark', True), plan)   # no live move had a spark: auto-wave holds it, and preview shows it: his Go
                self.assertEqual((plan['auto'] or {}).get('code'), None if mode == 'preview' else 'first_live_kind')
                self.assertIn('plan looks again: lock_sparkle: unknown_or_special_cell:3,4', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))
                if mode == 'preview':   # the next plan of the same board had no spark
                    self.assertNotIn('first_live_kind', self.app.plan(self.picture()))

    def test_a_mark_that_stays(self):
        """It asks one time for each plan. The next tap on Plan is another plan."""
        self.app.start()
        for _ in range(2):
            self.assertEqual(self.app.plan(self.picture((3, 4)))['need']['code'], 'lock_sparkle')
            self.refused(self.app.plan(self.picture((3, 4)), self.picture((3, 4))), '3,4')

    def test_what_the_first_picture_said_goes_with_the_plan(self):
        """A move without a result: the first picture after it says that the HP bar was full before and after. That line comes with the plan, also when the service asks for more pictures in between."""
        full = dict(bars='one_a100')
        self.app.start()
        self.go(tb.frame(**full), tb.frame(**full))
        self.assertEqual(self.app.plan(self.picture((3, 4), **full))['need']['code'], 'lock_sparkle')
        plan = self.app.plan(self.picture(**full), self.picture(**full))
        self.assertEqual(len([line for line in plan['warnings'] if 'was full before and after the move' in line]), 1, plan)

    def test_every_other_unknown_rune_is_refused_at_once(self):
        """No locked rune beside it, no locked rune on the board, a rune that the owner set (his word is about ONE picture), and another path for the same picture."""
        self.app.start()
        self.refused(self.app.plan(self.picture((5, 0))), '5,0', text=core.PHONE['unknown_rune'])
        self.refused(self.app.plan(self.picture((3, 4), of=None)), '3,4', text=core.PHONE['unknown_rune'])
        first = self.app.plan(self.picture((3, 4)))
        self.assertEqual(first['need']['code'], 'lock_sparkle')
        self.refused(self.app.plan(frame=first['frame_ids'][0], cells=[dict(cell='5,0', base='f', touch=True)]), '3,4')

    def test_a_rune_that_he_set_beside_a_locked_one(self):
        """Issue #194: such a path came, and then each Go was refused, because the light of the locked rune changes the pixels of the rune that he set. Now he reads it at once, and the board pane keeps its reading."""
        self.app.start()
        frame = self.app.plan(self.picture())['frame_ids'][0]
        for cell, base, touch in (('3,4', 'h', True), ('5,1', 'l', False)):   # at a side of 4,4, and only at a corner of 4,2
            answer = self.app.plan(frame=frame, cells=[dict(cell='5,0', base='f', touch=True), dict(cell=cell, base=base, touch=touch)])
            self.assertEqual((answer['refused']['code'], answer['refused']['cells'], answer['refused']['phone'], answer['refused']['again']), ('owner_cell_lock', [cell], phone_texts.LATER['owner_cell_lock'], 'look'), answer)
            self.assertEqual((answer['reading']['frame'], len(answer['reading']['cells'])), (frame, 2))
        self.assertEqual((self.session.folder / 'actions.log').read_text(encoding='utf-8').count('| guarded spin '), 1)   # the first plan: no search for the others
        plan = self.app.plan(frame=frame, cells=[dict(cell='5,0', base='f', touch=True)])   # no locked rune beside it
        self.assertTrue(self.app.confirm(plan['plan'], lambda: self.picture())['go'], plan)


class Texts(tb.Http):
    def test_an_unnamed_glow_gives_the_phone_text_and_no_option_of_the_pc(self):
        picture = cv2.imread(str(FIX / 'wo127' / 'sticky-b4w5-board.png'))   # the butterfly-badge runes: the tools want --sticky from the operator
        self.app.start(mode='preview')
        refused = self.app.plan(tb.frame(picture))['refused']
        self.assertEqual((refused['code'], refused['cells']), ('sticky_look_unnamed', ['0,2', '3,3']), refused)
        self.assertEqual(refused['phone'], core.PHONE['sticky_look_unnamed'])
        self.assertEqual(rules.pc_only(refused['text'] + refused['phone']), [], refused['text'])
        self.assertTrue(refused['text'].endswith('In the app: ' + refused['phone']))
        self.assertIn('--sticky', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))   # the log keeps the whole text of the tools
        self.auto()
        answer = self.app.plan(tb.frame(picture))   # in auto-wave the same stop ends auto, as every refusal does
        self.assertEqual((answer['refused']['code'], answer['auto']['may_continue']), ('sticky_look_unnamed', False), answer)

    def test_the_sticky_defender_by_its_name_still_stops_here(self):
        """Round 2, Medium 1: the entry of the defender list goes on only with --sticky, which the service does not take: with the name the service stops as before, and says so in words of the phone."""
        shot = lambda: tb.raw(tb.filled(80, arena=True), cv2.imread(str(FIX / 'wo127' / 'sticky-b4w5-board.png')))   # noqa: E731
        name = defender_list.entry(defender_list.current(), 'sticky')['names'][1]
        self.app.start(mode='preview')
        self.assertEqual(self.app.read(shot(), defender=name)['read']['defender'], name)
        refused = self.app.plan(shot())['refused']
        self.assertEqual((refused['code'], refused['phone']), ('defender_list', core.PHONE['defender_list']), refused)
        self.assertEqual(rules.pc_only(refused['text']), [], refused['text'])
        self.assertIn('plan_handoff:defender_list:sticky', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))


class Kinds(unittest.TestCase):
    PLAIN = ['--spin-frame', '--dry', '--raw-board-log', '--combo-policy=auto', '--max-moves=120']

    def kinds(self, options=(), log='', **call):
        return first_live.kinds(call, [*self.PLAIN, *options], log)

    def signs(self, options=(), log='', **call):
        return [name for name, found in first_live.signs(call, [*self.PLAIN, *options], log).items() if found]

    def test_the_list_is_one_place_and_an_entry_goes_only_after_its_live_proof(self):
        """A change of this list needs the live proof of the kind (the header of first_live.py) as a row of PROVEN: name the run folder in the commit that changes these lines."""
        self.assertEqual((tuple(first_live.HELD), tuple(first_live.PROVEN)), (NAMES, GONE))
        self.assertIn('ONLY after its live proof', first_live.__doc__)

    def test_an_entry_that_only_leaves_the_list_holds_auto_wave_as_before(self):
        """Work order 174: a kind stops to hold with its row in PROVEN and in no other way. Without its entry the texts have no words for it, but they stand. An entry that comes back holds at once, also
        beside its row (review 174, F3)."""
        with patch.dict(first_live.HELD):
            del first_live.HELD['sticky']
            self.assertEqual(self.kinds(animated=((2, 3),)), ['sticky'])
            for text in (first_live.reason(['sticky']), first_live.warning(['sticky'])):
                self.assertIn('(sticky)' if text.startswith('first live use') else 'first_live_kind: sticky: ', text)
                self.assertIn('this board has a mark without a live proof. ', text)
        with patch.dict(first_live.PROVEN):
            del first_live.PROVEN['no_entry_sign']
            self.assertEqual(self.kinds(['--no-solvable=w']), ['no_entry_sign'])
        for name, options, call in (('no_entry_sign', ['--no-solvable=w'], {}), ('grid', [], dict(overlay='grid'))):
            with patch.dict(first_live.HELD, {name: ('it went wrong on the phone', 'a board that went wrong')}):
                self.assertIn(name, first_live.PROVEN)
                self.assertEqual(self.kinds(options, **call), [name])
                self.assertIn('this board has a board that went wrong. ', first_live.reason([name]))
            self.assertEqual(self.kinds(options, **call), [])

    def test_an_ordinary_plan_and_what_only_looks_like_a_kind(self):
        self.assertEqual(self.kinds(), [])
        self.assertEqual(self.kinds(animated=(), shocked=(), shocked_series=()), [])
        self.assertEqual(self.kinds(['--stop-cell=2,3', '--no-end-cell=2,3', '--first-wave-no=w']), [])   # typed stop cells and a first-batch rule: no kind of the list
        shields = '[TOS] SHIELD_CELLS=4,1 5,3 3,4 (a glass shield)\n'
        self.assertEqual(self.signs(['--shield-rule=keep_one'], shields), [])                              # glass runes without a mark on one of them: played before work order 127
        self.assertEqual(self.signs(['--shield-rule=keep_one', '--start=0,0', '--end=5,4'], shields), [])   # GO and END on plain runes

    def test_each_kind_by_its_own_sign(self):
        shields = '[TOS] SHIELD_CELLS=4,1 5,3 3,4 (a glass shield)\n'
        self.assertEqual(self.signs(['--no-solvable=w']), ['no_entry_sign'])
        self.assertEqual((self.signs(['--avoid-clear=g', '--avoid-clear-penalty=99']), self.kinds(['--avoid-clear=g'], spark=True)), (['lock_glow'], ['lock_spark']))   # a spark on the first picture (issue #185)
        self.assertEqual(self.kinds(animated=((2, 3), (1, 4))), ['sticky'])
        self.assertEqual(self.signs(['--start=3,4', '--end=0,0'], shields), ['glass_under_go_end'])
        self.assertEqual(self.signs(['--start=0,0', '--end=5,3'], shields), ['glass_under_go_end'])
        self.assertEqual(self.kinds(animated=((4, 4),), shocked=((4, 4),)), ['shocked_cell'])                                   # a shocked cell is no sticky cell
        self.assertEqual(self.kinds(animated=((4, 4),), shocked=((4, 4),), shocked_series=('frame',) * 6), ['shocked_series'])   # the series path: never over HTTP today
        self.assertEqual(self.signs(['--l-groups=3']), ['l_shield'])   # work order 158: a rule of the panel
        self.assertEqual([self.signs([f'--shape-groups={value}']) for value in ('T,1', 'T,3,w', '+,2', '+,1,h')], [['t_shape'], ['t_shape'], ['plus_shape'], ['plus_shape']])   # work order 177: a live move of one shape proves nothing about the other
        self.assertEqual(self.kinds(['--l-groups=2,w']), [])   # an L of one type is the same shape
        self.assertEqual([self.kinds([option]) for option in ('--first-runes=13', '--first-wave-have-enhanced=w,f', '--type-runes=w,6', '--equal-groups=w,f', '--most-combos=4')],   # work order 179: a live move of one of these shields proves nothing about the others
                         [['rune_count'], ['enhanced_runes'], ['type_runes'], ['equal_groups'], ['most_combos']])
        many = ['two_match', 'turned_runes', 'turned_number', 'turned_start', 'lock_glow', 'rune_count', 'type_runes', 'equal_groups', 'most_combos']
        self.assertRegex(first_live.label(many), r'^[a-z][a-z_]{0,39}(\+[a-z][a-z_]{0,39}){0,7}$')   # KINDS of Answers.kt: a ninth name takes the plan away from the app
        self.assertEqual(self.kinds(['--2-match=h']), ['two_match'])   # work order 168: 2消, a rule of the panel, in three kinds: a live wave of one proves nothing about the others
        self.assertEqual([self.kinds(['--2-match=h', f'--2-match-when={when}']) for when in ('all', 'first', 'later')], [['two_match'], ['two_match_first'], ['two_match_later']])
        self.assertEqual(self.signs(['--no-solvable=w', '--avoid-clear=g'], animated=((0, 0),)), ['no_entry_sign', 'lock_glow', 'sticky'])
        self.assertEqual(first_live.label(['lock_glow', 'sticky']), 'lock_glow+sticky')
        self.assertEqual(self.signs(overlay=tb.seam.spin_one.grid_board.PLANNED), ['grid'])   # work order 164: a board under the green grid (bridge/test_grid.py plays it)

    def test_a_kind_with_a_live_proof_takes_no_other_kind_with_it(self):
        """Work order 174: each kind of PROVEN beside each one of HELD holds as that one alone, and all kinds of PROVEN together hold nothing."""
        shields = '[TOS] SHIELD_CELLS=0,0 (a glass shield)\n'
        proven = {'no_entry_sign': (['--no-solvable=w'], {}), 'glass_under_go_end': (['--start=0,0', '--end=5,4'], {}), 'l_shield': (['--l-groups=3'], {}), 'grid': ([], dict(overlay='grid')),
                  'lock_glow': (['--avoid-clear=g'], {}), 't_shape': (['--shape-groups=T,2'], {}), 'plus_shape': (['--shape-groups=+,1'], {})}
        held = {'lock_spark': ([], dict(spark=True)), 'sticky': ([], dict(animated=((2, 3),))), 'shocked_cell': ([], dict(animated=((4, 4),), shocked=((4, 4),))),
                'shocked_series': ([], dict(animated=((4, 4),), shocked=((4, 4),), shocked_series=('frame',) * 6)), 'two_match': (['--2-match=h'], {}),
                'two_match_first': (['--2-match=h', '--2-match-when=first'], {}), 'two_match_later': (['--2-match=h', '--2-match-when=later'], {}), 'owner_cells': ([], dict(owner_cells={(1, 1): ('w', False)})),
                'turned_runes': (['--convert=start:10'], {}), 'turned_number': (['--convert=start:6'], {}), 'turned_start': (['--convert=start:10'], {}),   # work order 173: the last two come with the first one
                'rune_count': (['--first-runes=13'], {}), 'enhanced_runes': (['--first-wave-have-enhanced=l,d'], {}), 'type_runes': (['--type-runes=w,6'], {}), 'equal_groups': (['--equal-groups=w,f'], {}),   # work order 179
                'most_combos': (['--most-combos=4'], {})}
        self.assertEqual((tuple(proven), set(held)), (GONE, set(NAMES)))
        for name, (options, call) in proven.items():
            self.assertEqual((self.signs(options, shields, **call), self.kinds(options, shields, **call)), ([name], []))
            for other, (more, with_it) in held.items():
                log = shields + f"[TOS] CONVERT_RESULT=start:10 {'Fire' if other == 'turned_start' else 'Wood'} from 0,0: ok\n" * other.startswith('turned_')
                self.assertEqual(self.kinds([*options, *more], log, **call, **with_it), [*['turned_runes'] * (other in ('turned_number', 'turned_start')), other], (name, other))
        self.assertEqual(self.kinds([o for options, _ in proven.values() for o in options], shields, overlay='grid'), [])

    def test_each_kind_whose_proof_is_a_line_of_the_log(self):
        """Issue #195, L2: the line after a move comes only for a kind of first_live.AFTER that still holds. So each demand of a shield that counts stands there, and each shape but the L."""
        import shield_counts
        self.assertEqual(first_live.AFTER, dict(shapes=tuple(self.signs([f'--shape-groups={shape},1'])[0] for shape in 'T+'), shield=tuple(self.kinds([f'{option}=x'])[0] for option in shield_counts.OPTIONS)))

    def test_the_texts_for_the_phone_name_no_option(self):
        for name in first_live.HELD:
            for text in (first_live.reason([name]), first_live.warning([name])):
                self.assertIn(name, text)
                self.assertNotIn('--', text)
        self.assertEqual([text for text in core.PHONE.values() if '--' in text], [])

    def test_every_option_of_spin_sh_has_its_place(self):
        """A new option of spin.sh must be put in one of the four lists: one that opens a kind of board and that the app cannot set belongs in NOT_HERE, so that no text tells the user to run it."""
        text = (tb.seam.SCRIPTS / 'spin.sh').read_text(encoding='utf-8')
        options = {key for keys in re.findall(r'^\s+(--[a-z0-9|-]+)\)', text, re.M) for key in keys.split('|')}
        self.assertLessEqual({'--sticky', '--2-match'}, options)
        self.assertEqual(options - set(rules.FLAGS) - set(rules.SESSION) - set(rules.ALWAYS), set(rules.NOT_HERE))
        self.assertFalse(set(rules.NOT_HERE) & set(rules.FLAGS))

    def test_a_sentence_with_an_option_that_the_app_cannot_set_is_cut(self):
        entry = defender_list.entry(defender_list.current(), 'sticky')
        for text in (defender_list.stop_text(entry), 'sticky_looks_shocked:4,4: white with blue lightning: a shocked rune (電擊) has another rule (--dissolve-later, --shocked-series). HAND',
                     'plan_handoff:defender_skill:sticky: the icon does not give the cells. With --sticky the tools read them, else HAND'):
            self.assertTrue(rules.pc_only(text), text)
            answer = core.named(text).answer()
            self.assertEqual(rules.pc_only(answer['text']), [], answer['text'])
            self.assertTrue(answer['text'].endswith('In the app: ' + answer['phone']), answer['text'])
            self.assertTrue(answer['text'].startswith(answer['code']) or answer['text'].startswith('plan_handoff:' + answer['code']), answer['text'])
        for text in ('plan_handoff:shield_decision: shields on the board: give --shield-rule=keep_one or --shield-rule=clear_all', 'ABORT=first-combos first=2 required=>=5',
                     'run again with --defender NAME', 'gate: run drag.py --allow-kind purify_mark'):   # options that the app can set, fields of a session, another tool: nothing is cut
            self.assertEqual(core.named(text).answer()['text'], text)
        read = core.named('read_defender: run `status.py --capture --run DIR --defender NAME`').answer()['text']   # the read of a defender keeps its command and its own part for the app
        self.assertTrue('status.py --capture' in read and read.endswith(core.READ_HINT), read)


def lines_of(cells, never=None):
    """The cells of BOARD ({(x, y): letter}) that stand in a line of three or more of one type. '?': a rune that nobody can know."""
    threes = [[(x + i * dx, y + i * dy) for i in range(3)] for x, y in cells for dx, dy in ((1, 0), (0, 1))]
    return {c for three in threes if len(found := {cells.get(c, '?') for c in three}) == 1 and not found & {'?', never} for c in three}


def groups_of(cells, gone):
    """The cells GONE as groups: runes of one type that touch each other are one combo."""
    left, out = set(gone), []
    while left:
        group, todo = set(), [left.pop()]
        while todo:
            x, y = todo.pop()
            group.add((x, y))
            near = {c for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if c in left and cells[c] == cells[x, y]}
            left -= near
            todo += near
        out.append(group)
    return out


def is_l(group):
    """An L of five: two arms of three with one corner, in one of the four directions."""
    return any(group == {(x, y), (x + dx, y), (x + 2 * dx, y), (x, y + dy), (x, y + 2 * dy)} for x, y in group for dx in (1, -1) for dy in (1, -1))


def t_stem(group):
    """(dx, dy): the way of the stem of a T of five runes, from the middle of its bar; None: no T."""
    return next(((dx, dy) for x, y in group for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)) if group == {(x, y), (x + dy, y + dx), (x - dy, y - dx), (x + dx, y + dy), (x + 2 * dx, y + 2 * dy)}), None)


def is_plus(group):
    return any(group == {(x, y), (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} for x, y in group)


class Move:
    """One move of golden/live-proofs.json, played by the rules of the game alone: the finger changes the rune it holds with the rune of the next cell, lines of three clear, runes fall. No code of the tools."""

    def __init__(self, row, lost=None):
        self.row = row
        self.start = {(x, y): c for y, line in enumerate(row['start'].split()) for x, c in enumerate(line)}
        self.after = {(x, y): c for y, line in enumerate(row['after'].split()) for x, c in enumerate(line)} if row['after'] else {}
        self.route = [tuple(map(int, c.split(','))) for c in row['route'].split()]
        self.released = dict(self.start)
        for a, b in itertools.pairwise(c for i, c in enumerate(self.route) if i != lost):
            assert max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1, (a, b)
            self.released[a], self.released[b] = self.released[b], self.released[a]

    def play(self, never=None, first_only=False, fell=(), taken=(), ids=None):
        """(the groups of each batch, the settled board). FELL: for each column the runes that fell in, the first one first. TAKEN: the cells of that board whose rune a combo of new runes took. IDS {cell: a name}: moved
        with the runes."""
        cells, batches, new = dict(self.released), [], [iter(column) for column in fell or [''] * 6]
        while (gone := lines_of(cells, never)) and not (first_only and batches):
            batches.append(groups_of(cells, gone))
            self.fall(cells, gone, new)
            if ids is not None:
                self.fall(ids, gone, [iter(())] * 6)
        if taken:
            self.fall(cells, taken, [iter(())] * 6)
        return batches, cells

    @staticmethod
    def fall(cells, gone, new):
        for x in range(6):
            kept = [cells[x, y] for y in range(4, -1, -1) if (x, y) not in gone]
            kept += [next(new[x], '?') for _ in range(5 - len(kept))]
            cells.update({(x, 4 - n): c for n, c in enumerate(kept)})

    def where(self, cells):
        """{cell of CELLS: where its rune stands after the last batch of the plan, None: it cleared}"""
        ids = {c: c for c in self.start}
        for a, b in itertools.pairwise(self.route):
            ids[a], ids[b] = ids[b], ids[a]
        self.play(ids=ids)
        at = {one: cell for cell, one in ids.items()}
        return {cell: at.get(cell) for cell in cells}

    def cells(self, name):
        return [tuple(map(int, cell.split(','))) for cell in self.row.get(name, '').split()]

    def right(self, settled):
        """(the cells of SETTLED that can be known, those of them that the picture shows as they are)"""
        known = {c for c, letter in settled.items() if letter != '?'}
        return len(known), sum(settled[c] == self.after[c] for c in known)

    def rules(self):
        return dict(never=self.row.get('never'), first_only='grid' in self.row['kinds'], fell=self.row.get('fell', '').split(), taken=self.cells('taken'))


class Proofs(unittest.TestCase):
    """Work order 174 (issue #171): what stands behind each row of first_live.PROVEN."""
    MOVES = json.loads((HERE / 'golden' / 'live-proofs.json').read_text(encoding='utf-8'))['moves']

    def played(self, kind):
        return {name: Move(self.MOVES[name], self.MOVES[name].get('lost')) for name in first_live.PROVEN[kind].moves}

    def test_every_kind_is_held_or_has_its_proof(self):
        """This test fails when an entry leaves HELD without a proof, and when a row of PROVEN has no moves behind it."""
        names = list(first_live.signs({}, [], ''))
        self.assertEqual(sorted([*first_live.HELD, *first_live.PROVEN]), sorted(names))   # one of the two for each name, never both
        for kind, proof in first_live.PROVEN.items():
            with self.subTest(kind):
                self.assertRegex(proof.day, r'^20\d\d-\d\d-\d\d$')
                self.assertGreaterEqual(len(proof.moves), 2)
                self.assertEqual({self.MOVES[name]['run'] for name in proof.moves}, set(proof.runs))
                self.assertEqual({name for name, row in self.MOVES.items() if kind in row['kinds']}, set(proof.moves))
                self.assertTrue(len(proof.found) > 30 and len(proof.shows) > 60, proof)
        self.assertEqual({k for row in self.MOVES.values() for k in row['kinds']}, set(first_live.PROVEN))

    def test_each_move_landed_as_planned(self):
        """Each cell of the settled board that can be known is right, and the banner of the game counts the first batch of the plan."""
        known = {}
        for name, row in self.MOVES.items():
            with self.subTest(name):
                move = Move(row, row.get('lost'))
                batches, settled = move.play(**move.rules())
                self.assertEqual(len(batches[0]), row.get('batch', len(batches[0])))
                if move.after:
                    known[name], right = move.right(settled)
                    self.assertEqual(right, known[name])
                    self.assertNotEqual(settled, move.start)
                else:   # the enemy died: the runes that stood after the first batch
                    gone = set().union(*batches[0])
                    self.assertEqual(''.join('.' if (x, y) in gone else move.released[x, y] for y in range(5) for x in range(6)), row['left'].replace(' ', ''))
                    known[name] = 30 - len(gone)
                if 'lost' in row:   # the finger lost one corner of the route: with it two cells of L1 and one of o1 are wrong. The groups of L1 are the same with and without it
                    before, _, after = move.route[row['lost'] - 1:row['lost'] + 2]
                    self.assertEqual((abs(before[0] - after[0]), abs(before[1] - after[1])), (1, 1))
                    whole = Move(row)
                    first, board_of_it = whole.play(**whole.rules())
                    known_then, right_then = whole.right(board_of_it)
                    self.assertEqual((name, known_then, right_then), {'L1': ('L1', 15, 13), 'o1': ('o1', 9, 8)}[name])
                    self.assertEqual(sorted(map(sorted, first[0])) == sorted(map(sorted, batches[0])), name == 'L1')
        self.assertEqual(known, dict(n2=12, m2=11, h2=30, h4=10, L1=15, L2=15, L3=9, L4=9, L5=5, L6=6, L7=6, L8=6, L9=9, L10=6, o1=16, t002=3, t003=4, t005=6, t006=4, t013=7, a3=12))

    def test_the_runes_with_the_no_entry_sign_stayed(self):
        lines = {}
        for name, move in self.played('no_entry_sign').items():
            settled = move.play(never='w')[1]
            water = [c for c, letter in settled.items() if letter == 'w']
            self.assertEqual((sum(c == 'w' for c in move.start.values()), len(water), sum(move.after[c] == 'w' for c in water)), (6, 6, 6), name)   # the six signed runes, each one at its place in the picture
            lines[name] = sorted(c for c in lines_of(move.released) - lines_of(move.released, 'w'))
            if lines[name]:   # without the rule these three had cleared, and new runes stood in their cells
                self.assertEqual((move.right(move.play()[1])[0], move.right(settled)), (9, (12, 12)), name)
        self.assertEqual(lines, dict(n2=[(2, 0), (3, 0), (4, 0)], m2=[]))   # n2: a line of three signed Water runes stood at the release

    def test_go_and_end_stood_on_glass_runes(self):
        glass = {name: [cell in self.MOVES[name]['glass'].split() for cell in (self.MOVES[name]['route'].split()[0], self.MOVES[name]['route'].split()[-1])] for name in self.played('glass_under_go_end')}
        self.assertEqual(glass, {'h2': [True, False], 'h4': [False, True]})
        self.assertTrue(all(int(self.MOVES[name]['damage'].replace(',', '')) > 10**11 for name in glass))   # 起結有序: a move that breaks the rule does nothing

    def test_three_l_shapes_in_each_first_batch(self):
        for name, move in self.played('l_shield').items():
            first = move.play(first_only=True)[0][0]
            self.assertEqual((sum(map(is_l, first)), len(first)), (3, self.MOVES[name]['batch']), name)
            self.assertGreater(int(re.match('[0-9,]+', self.MOVES[name]['damage'])[0].replace(',', '')), 1, name)   # the shield makes it 1 when the shapes are not there
        self.assertFalse(is_l({(0, 0), (1, 0), (2, 0), (1, 1), (1, 2)}))   # a T
        self.assertFalse(is_l({(0, 0), (1, 0), (2, 0), (0, 1), (0, 2), (0, 3)}))   # six runes

    def test_a_t_and_a_plus_in_each_first_batch(self):
        """Issue #180: at a T shield and at a + shield. The first batch of the plan has the shape, and the banner of the game has the number of its combos."""
        stems = {}
        for kind, there in (('t_shape', t_stem), ('plus_shape', is_plus)):
            for name, move in self.played(kind).items():
                first = move.play()[0][0]
                hits = [there(group) for group in first if there(group)]
                self.assertEqual((len(hits), len(first)), (1, self.MOVES[name]['batch']), name)
                self.assertGreater(int(self.MOVES[name]['damage'].replace(',', '')), 10**11, name)   # the shield makes it 1 when the shape is not there
                stems[name] = hits[0]
        self.assertEqual(stems, dict(t002=(1, 0), t003=(0, -1), t005=True, t006=True))   # a T on its side and one upside down: before them each played T stood upright
        self.assertEqual((t_stem({(0, 0), (0, 1), (0, 2), (1, 2), (2, 2)}), is_plus({(0, 0), (1, 0), (2, 0), (1, 1), (1, 2)})), (None, False))   # an L and a T

    def test_the_plan_clears_no_locked_rune(self):
        """Issue #168: each rune under the lock glow is followed through the route and the falls. None goes in a batch of the plan. In t013 a new Wood fell between two of them and took them."""
        for name, move in self.played('lock_glow').items():
            stand = move.where(move.cells('locked'))
            self.assertEqual({move.start[cell] for cell in stand}, {'g'}, name)
            self.assertNotIn(None, stand.values(), name)
            self.assertLessEqual(set(move.cells('taken')), set(stand.values()), name)
            settled = move.play(**move.rules())[1]
            self.assertEqual(sum(letter == 'g' for letter in settled.values()), len(stand) - len(move.cells('taken')), name)

    def test_only_the_first_batch_cleared_under_the_grid(self):
        played = self.played('grid')
        self.assertTrue(all(self.MOVES[name]['combos'] == self.MOVES[name]['batch'] for name in played))   # the counter of the game stopped at the first batch
        stood = [name for name, move in played.items() if move.after and lines_of(move.after)]
        self.assertEqual(stood, ['L1', 'L3', 'L9'])   # a line of three on the settled board, and the enemy lives: without the grid it would have cleared
        batches, settled = played['L1'].play()   # power: with cascades the replay of this move is another board
        self.assertGreater(len(batches), 1)
        known, right = played['L1'].right(settled)
        self.assertLess(right, known)

    @recorded_runs
    def test_the_file_has_what_the_plan_logs_have(self):
        for name, row in self.MOVES.items():
            text = (SHOTS / row['run'] / row['log']).read_text(encoding='utf-8')
            board = [''.join(LETTER[re.match('[A-Za-z]+', cell)[0]] for cell in line.split(',')) for line in re.findall(r'^\[TOS\] BOARD_ROW[0-4]=(.*)$', text, re.M)]
            self.assertEqual((' '.join(board), re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)[1].strip()), (row['start'], row['route']), name)

    @recorded_runs
    def test_the_picture_at_the_release_shows_the_board_of_the_plan(self):
        """The whole route landed. The runes that dissolve on the picture have no name there."""
        for name, row in self.MOVES.items():
            if 'released' in row:
                seen, board = turned_runes.read(spin_one.take_grid(tb.seam.decode((SHOTS / row['released']).read_bytes())[1])[0]), Move(row).released
                named = {cell: letter for cell, letter in seen.items() if letter is not None}
                self.assertEqual({cell: letter for cell, letter in named.items() if letter != board[cell]}, {}, name)
                self.assertGreaterEqual(len(named), 13, name)   # 18 to 24 for the shapes

    @recorded_runs
    def test_the_file_has_what_the_pictures_after_the_moves_show(self):
        """Issue #173 (review 174, F4): the board after each move, which was read by eye, is the one that the reader of the tools reads on the settled picture. It reads no rune with a mark (GO, END, glass, a badge)."""
        for name, row in self.MOVES.items():
            self.assertEqual('settled' in row, row['after'] is not None, name)
            if row['after']:
                frame, _ = spin_one.take_grid(tb.seam.decode((SHOTS / row['settled']).read_bytes())[1])
                seen, board = turned_runes.read(frame), Move(row).after
                self.assertEqual({cell: letter for cell, letter in seen.items() if letter not in (None, board[cell])}, {}, name)
                self.assertGreaterEqual(sum(letter is not None for letter in seen.values()), 28 - len(Move(row).cells('marked')), name)


if __name__ == '__main__':
    unittest.main()
