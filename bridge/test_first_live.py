"""Work order 127 round 2 (review 127, Medium 2): the kinds of board that no live wave has proven (first_live.py), through the HTTP interface of the bridge. No recordings, no device, no adb.

The boards are the fixtures of the tools (fixtures/wo127 and fixtures/marks: 450x540, no HUD) on the grey picture of test_bridge.py; the planner, the gate and the wave rules are the real ones.
  Planned   each kind plans in preview with its mark and the user gets a GO; in auto-wave the same plan stops auto and gets no GO; an ordinary board is not marked. The boards: the recorded
            board with the sign, and for the three other kinds the gallery board of the bridge tests with the recorded special cells in it (the plain cells of a recorded board need the
            local cell model; the gallery cells do not)
  Recorded  the three whole recorded boards (lock glow, sticky, GO/END on glass) plan with their mark: 3 tests, they skip without the local cell model (TOS_CELLS_DATA)
  Texts     what reaches the app never tells the user to run an option that the app cannot set (`--sticky`, `--shocked-series`)
  Kinds     first_live.kinds on made-up plans (the series path cannot come over HTTP), and the list itself
"""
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
import rules  # noqa: E402
import turn  # noqa: E402

FIX = tb.FIX
DATA = Path(os.environ.get('TOS_CELLS_DATA') or enhanced.DATA)
model = unittest.skipUnless((DATA / 'models/ACTIVE').is_file() or (DATA / 'model.npz').is_file(), 'no cell model (set TOS_CELLS_DATA)')
NAMES = ('no_entry_sign', 'lock_glow', 'sticky', 'glass_under_go_end', 'shocked_series', 'shocked_cell', 'l_shield', 'two_match', 'two_match_first', 'two_match_later', 'turned_runes', 'turned_number', 'turned_start', 'grid',
         'owner_cells')   # the last one: work order 161, test_board_service.py; the three `turned_`: work order 173, test_turned.py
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

    def test_a_no_entry_sign_board(self):
        self.kind('no_entry_sign')

    def test_a_lock_glow_board(self):
        self.kind('lock_glow')

    def test_a_go_or_end_mark_on_a_glass_rune(self):
        self.kind('glass_under_go_end')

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
        self.assertEqual(plan.get('first_live_kind'), name, plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: tb.frame(recorded(name)))['go'])

    def test_the_recorded_lock_glow_board(self):
        self.kind('lock_glow')

    def test_the_recorded_sticky_board(self):
        self.kind('sticky')

    def test_the_recorded_glass_board(self):
        self.kind('glass_under_go_end')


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

    def test_the_list_is_one_place_and_an_entry_goes_only_after_its_live_proof(self):
        """A change of this list needs the live proof of the kind (the header of first_live.py): name the run folder in the commit that changes this line."""
        self.assertEqual(tuple(first_live.HELD), NAMES)
        self.assertIn('ONLY after its live proof', first_live.__doc__)

    def test_an_ordinary_plan_and_what_only_looks_like_a_kind(self):
        self.assertEqual(self.kinds(), [])
        self.assertEqual(self.kinds(animated=(), shocked=(), shocked_series=()), [])
        self.assertEqual(self.kinds(['--stop-cell=2,3', '--no-end-cell=2,3', '--first-wave-no=w']), [])   # typed stop cells and a first-batch rule: no kind of the list
        shields = '[TOS] SHIELD_CELLS=4,1 5,3 3,4 (a glass shield)\n'
        self.assertEqual(self.kinds(['--shield-rule=keep_one'], shields), [])                              # glass runes without a mark on one of them: played before work order 127
        self.assertEqual(self.kinds(['--shield-rule=keep_one', '--start=0,0', '--end=5,4'], shields), [])   # GO and END on plain runes

    def test_each_kind_by_its_own_sign(self):
        shields = '[TOS] SHIELD_CELLS=4,1 5,3 3,4 (a glass shield)\n'
        self.assertEqual(self.kinds(['--no-solvable=w']), ['no_entry_sign'])
        self.assertEqual(self.kinds(['--avoid-clear=g', '--avoid-clear-penalty=99']), ['lock_glow'])
        self.assertEqual(self.kinds(animated=((2, 3), (1, 4))), ['sticky'])
        self.assertEqual(self.kinds(['--start=3,4', '--end=0,0'], shields), ['glass_under_go_end'])
        self.assertEqual(self.kinds(['--start=0,0', '--end=5,3'], shields), ['glass_under_go_end'])
        self.assertEqual(self.kinds(animated=((4, 4),), shocked=((4, 4),)), ['shocked_cell'])                                   # a shocked cell is no sticky cell
        self.assertEqual(self.kinds(animated=((4, 4),), shocked=((4, 4),), shocked_series=('frame',) * 6), ['shocked_series'])   # the series path: never over HTTP today
        self.assertEqual(self.kinds(['--l-groups=3']), ['l_shield'])   # work order 158: a rule of the panel
        self.assertEqual(self.kinds(['--2-match=h']), ['two_match'])   # work order 168: 2消, a rule of the panel, in three kinds: a live wave of one proves nothing about the others
        self.assertEqual([self.kinds(['--2-match=h', f'--2-match-when={when}']) for when in ('all', 'first', 'later')], [['two_match'], ['two_match_first'], ['two_match_later']])
        self.assertEqual(self.kinds(['--no-solvable=w', '--avoid-clear=g'], animated=((0, 0),)), ['no_entry_sign', 'lock_glow', 'sticky'])
        self.assertEqual(first_live.label(['no_entry_sign', 'sticky']), 'no_entry_sign+sticky')
        self.assertEqual(self.kinds(overlay=tb.seam.spin_one.grid_board.PLANNED), ['grid'])   # work order 164: a board under the green grid (bridge/test_grid.py plays it)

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


if __name__ == '__main__':
    unittest.main()
