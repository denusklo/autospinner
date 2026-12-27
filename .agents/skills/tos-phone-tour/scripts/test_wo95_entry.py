"""Work order 95 (issue #63): `stage_entry.py`, the checked sequence from the stage row to 確定. No phone.

The pixels are the RECORDED frames of the stone run of 2026-12-17 (the local archive TOS_SHOTS; skipped without it), the words are the sanitized OCR boxes of fixtures/entry/boxes.json, the phone is
`entry_support.FakePhone` (a list of recorded frames per screen, rules for the taps and swipes, a log of every input). The good path and one test per stop:
the CLEAR row, a wrong stamina, a wrong fee, too little stamina or coins, a row with a lock or a note, the 背包上限已滿 dialog after the row tap (zero inputs after it), the wrong team,
no listed helper, a scroll that skips rows, a dialog name that is not the wanted helper, a slot that does not show the helper, a BLOCKING stage reading, entries to look at, a refused sheet,
a dialog after 確定. Not proven here: the phone itself (see REPORT, WO95).
"""
import contextlib
import io
import json
from pathlib import Path
import re
import tempfile
import unittest

import cv2

import ocr_cache
ocr_cache.install()

import entry_support as E  # noqa: E402
import helper  # noqa: E402
import make_entry_fixtures as MF  # noqa: E402
import stage_entry as SE  # noqa: E402
import stage_plan as sp  # noqa: E402

HAVE = E.have_archive()
SRC = Path(SE.__file__).read_text(encoding='utf-8')
ZERO = dict(row=0, slot=0, helper_row=0, select=0, swipe=0, tab=0, confirm=0, battle=0, team=0)
STAGE = '遙古獸鳴‧木'
FEE_TEXT = '所需金：200,000'   # the third field of the row in the fixture
HELPER = '公主 ‧ 夜刀神十香'


def reading(plan_id='diva-hell', titles=None, stage=None, **extra):
    """A STAGE-INFO.json stand-in with a row for every wave of the plan (as test_wo94_sheet does)."""
    plan = json.loads((sp.PLANS / f'{plan_id}.json').read_text(encoding='utf-8-sig'))
    last, rows = len(plan['waves']), []
    for n in range(1, last + 1):
        label = 'RANDOM' if n == 1 else 'BOSS' if n == last else f'WAVE {n}'
        rows.append(dict(label=label, enemies=[dict(bars=[dict(skills=[dict(title=f'【{t}】') for t in (titles or {}).get(n, [])])])]))
    return dict(stage=stage or STAGE, waves=rows, needs_look=[], blocking=[], **extra)


_PLANS = tempfile.TemporaryDirectory()
_BOUND = {}


def bound_plan(plan_id):
    """A copy of a shipped plan whose path and cost are those of the stone-run stage (review 95 M6: the plan must be the plan of THIS stage). The sheet, the waves and the team are the original's."""
    if plan_id not in _BOUND:
        plan = json.loads((sp.PLANS / f'{plan_id}.json').read_text(encoding='utf-8-sig'))
        plan['path'] = ['心動之約', '古神遺跡', STAGE]
        plan['cost'] = dict(stamina=15, coins=200000, tickets=0)
        path = Path(_PLANS.name) / f'{plan_id}.json'
        path.write_text(json.dumps(plan, ensure_ascii=False), encoding='utf-8')
        _BOUND[plan_id] = str(path)
    return _BOUND[plan_id]


class Run:
    """One run of the tool on a fake phone: the exit code, the printed lines, the phone, the out folder."""

    def __init__(self, phone, args=(), walk='clean', plan='diva-hell', team='1-29', stage=STAGE, stamina=15, fee=200000, helper_name=HELPER, gallery=None, defaults=True, bind=True, members=True, walk_code=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.phone = phone
        self.walked = []
        eyes = SE.Eyes(gallery or helper.Gallery([], 'test'))
        argv = ['--out', str(self.out), '--stage', stage, '--stamina', str(stamina), '--fee', str(fee), '--team', team, '--helper', helper_name]
        if defaults:
            argv += ['--team-incomplete-ok']
        if members:
            argv += ['--members-by-eye']
        if plan:
            argv += ['--plan', bound_plan(plan) if bind else plan]
        argv += list(args)

        def stub(out_dir, name):
            self.walked.append(Path(out_dir))
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            data = walk if isinstance(walk, dict) else reading(plan or 'diva-hell')
            if walk == 'blocking':
                data = reading(plan or 'diva-hell')
                data['blocking'] = ['WAVE 4: the portrait row shows more enemies than are in view']
            if walk == 'look':
                data = reading(plan or 'diva-hell')
                data['needs_look'] = [dict(where='WAVE 2 enemy 1', what='a skill text needs a look', crop='crops/x.png')]
            data = dict(data, stage=name)
            (Path(out_dir) / 'STAGE-INFO.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            if 'prep_info' in phone.screens:
                phone.goto('prep_info')
            return walk_code if walk_code is not None else 6 if walk == 'blocking' else 0
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.code = SE.main(argv, device=phone, eyes=eyes, walk=stub, sleep=lambda s: None, wait=ZERO)
        self.text = buf.getvalue()
        self.lines = [l for l in self.text.splitlines() if l.strip()]
        self.stop_lines = [l for l in self.lines if l.startswith('STOP')]
        self.taps_log = (self.out / 'taps.log').read_text(encoding='utf-8') if (self.out / 'taps.log').exists() else ''

    def close(self):
        self.tmp.cleanup()

    @property
    def inputs(self):
        return self.phone.inputs

    def confirm_taps(self):
        return [i for i in self.phone.inputs if i[0] == 'tap' and 760 <= i[1] <= 1030 and 2190 <= i[2] <= 2280]


def run(testcase, phone, **kw):
    r = Run(phone, **kw)
    testcase.addCleanup(r.close)
    return r


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class GoodPath(unittest.TestCase):
    def test_ready_without_confirm_sends_no_enter_tap(self):
        r = run(self, E.stone_run())
        self.assertEqual(r.code, 0, r.text)
        self.assertTrue(any(l.startswith('READY: all checks passed') for l in r.lines), r.text)
        self.assertEqual([i[0] for i in r.inputs], ['tap', 'tap', 'swipe', 'tap', 'tap'])   # row, helper slot, one scroll, helper row, 選擇
        self.assertEqual(r.confirm_taps(), [])
        self.assertEqual(r.phone.stray, [])
        summary = [l for l in r.lines if l.startswith('SUMMARY')][0]
        for part in ('stage=遙古獸鳴‧木', 'team=1-29', 'helper=公主·夜刀神十香', 'stamina_before=90/100', 'cost_stamina=15', 'coins_before=12345678', 'fee=200000', 'expected_stops=2', 'inputs=5', 'entered=no'):
            self.assertIn(part, summary)
        self.assertIn('ENTRY OK', summary)

    def test_confirm_taps_once_and_sees_the_battle(self):
        r = run(self, E.stone_run(), args=['--confirm'])
        self.assertEqual(r.code, 0, r.text)
        self.assertEqual(len(r.confirm_taps()), 1)
        self.assertEqual(r.inputs[-1], ('tap', 884, 2234))
        self.assertEqual(r.inputs[-2][0], 'tap')
        self.assertTrue(any(l.startswith('BATTLE the first wave') for l in r.lines), r.text)
        self.assertIn('entered=yes', r.text)
        self.assertIn('expected 75', r.text)

    def test_every_input_has_its_send_line_first(self):
        r = run(self, E.stone_run(), args=['--confirm'])
        sends = [l for l in r.taps_log.splitlines() if l.startswith('SEND ')]
        self.assertEqual(len(sends), len(r.inputs))
        for line, (kind, *pts) in zip(sends, r.inputs):
            self.assertTrue(line.startswith(f'SEND {kind} '), line)
        self.assertIn('stage_list row', sends[0])
        self.assertIn('prep_team helper_slot', sends[1])
        self.assertIn('helper_list: scroll', sends[2])
        self.assertIn('helper_list helper_row', sends[3])
        self.assertIn('helper_dialog select', sends[4])
        self.assertIn('prep_info confirm', sends[5])

    def test_the_run_leaves_its_state_and_the_helper_face(self):
        r = run(self, E.stone_run())
        saved = json.loads((r.out / 'entry.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['team'], '1-29')
        self.assertEqual(saved['state']['coins_before'], 12345678)
        self.assertTrue((r.out / SE.HELPER_FACE_FILE).is_file())
        self.assertTrue((r.out / 'stage-info' / 'STAGE-INFO.json').is_file())
        self.assertIn('ENTRY OK', (r.out / 'sheet-check.txt').read_text(encoding='utf-8'))
        self.assertTrue((r.out / 'entry.log').read_text(encoding='utf-8').count('SUMMARY') == 1)

    def test_the_degraded_mode_says_no_sheet(self):
        r = run(self, E.stone_run(), args=['--no-sheet'], plan=None)
        self.assertEqual(r.code, 0, r.text)
        self.assertIn('sheet=NO SHEET', r.text)
        self.assertNotIn('ENTRY OK', r.text)

    def test_a_listed_helper_in_the_given_order(self):
        r = run(self, E.stone_run(), helper_name='夢魘 ‧ 不存在,' + HELPER)
        self.assertEqual(r.code, 0, r.text)
        self.assertIn('HELPER 公主·夜刀神十香', r.text)

    def test_dry_reads_the_row_and_sends_nothing(self):
        r = run(self, E.stone_run(), args=['--dry'])
        self.assertEqual(r.code, 0, r.text)
        self.assertEqual(r.inputs, [])
        self.assertIn('DRY:', r.text)

    def test_the_water_row_is_found_by_its_name(self):
        r = run(self, E.stone_run(row=E.ROW_WATER), stage='遙古獸鳴‧水', plan=None, args=['--no-sheet'])
        self.assertEqual(r.inputs[0], ('tap', 600, 1642))


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class RowStops(unittest.TestCase):
    """Step 1: nothing is sent when the row is not as expected."""

    def stops(self, **kw):
        r = run(self, E.stone_run(), plan=None, args=['--no-sheet'], **kw)
        self.assertNotEqual(r.code, 0)
        self.assertEqual(r.inputs, [], r.text)
        self.assertEqual(len(r.stop_lines), 1, r.text)
        self.assertTrue(r.stop_lines[0].startswith('STOP step 1 row:'), r.text)
        return r

    def test_a_clear_row_is_refused(self):
        r = self.stops(stage='遙古獸鳴‧暗')
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertIn('CLEAR', r.stop_lines[0])
        self.assertIn('--replay', r.stop_lines[0])

    def test_replay_allows_a_clear_row(self):
        r = run(self, E.stone_run(row=E.ROW_DARK), stage='遙古獸鳴‧暗', plan=None, args=['--no-sheet', '--replay'])
        self.assertEqual(r.inputs[0], ('tap', 600, 481))

    def test_a_wrong_stamina(self):
        r = self.stops(stamina=20)
        self.assertIn('stamina 15, expected --stamina 20', r.stop_lines[0])

    def test_a_wrong_fee(self):
        r = self.stops(fee=100000)
        self.assertIn('coin fee of 200000, expected --fee 100000', r.stop_lines[0])

    def test_no_fee_line_when_a_fee_is_wanted_and_a_fee_line_when_none_is_wanted(self):
        r = self.stops(fee=0)
        self.assertIn('expected --fee 0', r.stop_lines[0])

    def battles_row(self, text='門：5'):
        phone = E.stone_run()
        phone.screens['stage_list'] = [E.load_frame('stage_list', E.edit('stage_list', {FEE_TEXT: text}))]
        return phone

    def test_a_list_that_hides_the_fee(self):
        """Issue #178: after the back arrow of 戰鬥準備 a fee stage shows 戰鬥：N in the place of the fee. The game takes the fee all the same, so the line alone is never `no fee`."""
        for fee, args in ((200000, ()), (200000, ('--list-from-portrait',)), (0, ())):
            with self.subTest(fee=fee, args=args):
                r = run(self, self.battles_row(), fee=fee, plan=None, args=['--no-sheet', *args])
                self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
                self.assertIn('the row shows 戰鬥：5 in the place of a coin fee', r.stop_lines[0])
                self.assertIn('open the list with its portrait', r.stop_lines[0])

    def test_a_stage_without_a_fee_needs_the_word_of_the_operator(self):
        r = run(self, self.battles_row(), fee=0, plan=None, args=['--no-sheet', '--list-from-portrait', '--dry'])
        self.assertEqual((r.code, r.inputs), (SE.EXIT_OK, []), r.text)
        self.assertIn('list_from_portrait=True', r.text)
        r = run(self, E.stone_run(), fee=0, plan=None, args=['--no-sheet', '--list-from-portrait'])   # a row that shows its fee
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn('coin fee of 200000, expected --fee 0', r.stop_lines[0])

    def test_a_row_with_neither_of_the_two_is_not_read(self):
        for text in ('：5', '5', '限時：3'):
            with self.subTest(text=text):
                r = run(self, self.battles_row(text), fee=0, plan=None, args=['--no-sheet', '--list-from-portrait'])
                self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        phone = E.stone_run()
        phone.screens['stage_list'] = [E.load_frame('stage_list', [b for b in E.edit('stage_list', {}) if b[0] != FEE_TEXT])]
        r = run(self, phone, fee=0, plan=None, args=['--no-sheet', '--list-from-portrait'])
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn('neither a coin fee nor 戰鬥：N', r.stop_lines[0])

    def test_the_stage_name_must_read_as_the_stage(self):
        r = self.stops(stage='完全不同的關卡')
        self.assertIn('no row reads as', r.stop_lines[0])
        self.assertIn('rows in view', r.stop_lines[0])

    def test_too_little_stamina_and_too_few_coins(self):
        low = E.stone_run()
        low.screens['stage_list'] = [E.load_frame('stage_list', E.edit('stage_list', {MF.STAMINA: '10/100'}))]
        r = run(self, low)
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn('not enough stamina: 10 of 100', r.stop_lines[0])
        self.assertIn('no refill', r.stop_lines[0])
        poor = E.stone_run()
        poor.screens['stage_list'] = [E.load_frame('stage_list', E.edit('stage_list', {MF.COINS: '150,000'}))]
        r = run(self, poor)
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn('not enough coins: 150000, the fee is 200000', r.stop_lines[0])

    def test_a_note_or_a_lock_on_the_row_stops(self):
        boxes = E.edit('stage_list', {})
        boxes.append(['鎖定中', 0.9, 700, 1100])
        phone = E.stone_run()
        phone.screens['stage_list'] = [E.load_frame('stage_list', boxes)]
        r = run(self, phone)
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn('not read cleanly: unexpected text 鎖定中', r.stop_lines[0])

    def test_the_level_text_must_be_on_the_row(self):
        boxes = E.edit('stage_list', {})
        boxes.append(['Lv. 1', 0.9, 700, 1100])
        phone = E.stone_run()
        phone.screens['stage_list'] = [E.load_frame('stage_list', boxes)]
        r = run(self, phone, plan=None, args=['--no-sheet', '--level', 'Lv. 1'])
        self.assertEqual(r.code, 0, r.text)
        r = run(self, E.stone_run(), plan=None, args=['--no-sheet', '--level', 'Lv. 3'])
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn("level 'Lv. 3' is not on the row", r.stop_lines[0])

    def test_two_rows_that_read_alike_are_ambiguous(self):
        boxes = E.edit('stage_list', {'遥古獸·光': '遥古獸·木'})
        phone = E.stone_run()
        phone.screens['stage_list'] = [E.load_frame('stage_list', boxes)]
        r = run(self, phone)
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn('ambiguous', r.stop_lines[0])

    def test_the_screen_must_be_the_stage_list(self):
        phone = E.stone_run()
        phone.goto('prep')
        r = run(self, phone)
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn('expected the 選擇關卡 stage list', r.stop_lines[0])


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class DialogAfterTheRowTap(unittest.TestCase):
    def test_the_bag_dialog_of_2026_12_17_stops_with_zero_inputs_after_the_row_tap(self):
        r = run(self, E.stone_run(after_row='bag_dialog'))
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertEqual(r.inputs, [('tap', 600, 1062)], 'one input: the row tap; nothing after the dialog showed (the old script tapped on over it)')
        self.assertEqual(len(r.stop_lines), 1)
        line = r.stop_lines[0]
        self.assertTrue(line.startswith('STOP step 2 row tap:'), line)
        self.assertIn('screen is dialog', line)
        self.assertIn('背包上限已', line)
        self.assertIn('no more input', line)
        self.assertIn('frame ', line)
        self.assertEqual(r.confirm_taps(), [])
        self.assertEqual(len(r.taps_log.splitlines()) >= 2, True)


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class TeamStops(unittest.TestCase):
    def test_the_wrong_team_of_2026_12_17_stops_and_switches_nothing(self):
        phone = E.stone_run()   # the screen shows team 1-29 (the slot that the user had left)
        r = run(self, phone, team='1-28', plan=None, args=['--no-sheet'])
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertEqual(r.inputs, [('tap', 600, 1062)])
        line = r.stop_lines[0]
        self.assertTrue(line.startswith('STOP step 3 team:'), line)
        self.assertIn('label 1-29', line)
        self.assertIn('1-28', line)
        self.assertIn('no team is switched without --select-team', line)

    def test_select_team_switches_once_and_verifies_the_label(self):
        phone = E.stone_run()
        phone.screens['prep_28'] = [E.load_frame('prep_1_28')]
        phone.add('prep', 'tap', E.TEAM_ICON, 'prep_28')
        r = run(self, phone, team='1-28', plan=None, args=['--no-sheet', '--select-team', '436,852'])
        self.assertEqual(r.inputs[:2], [('tap', 600, 1062), ('tap', 436, 852)])
        self.assertIn('TEAM switched with --select-team 436,852 and verified: 1-28', r.text)
        self.assertIn('prep_team team_icon', r.taps_log)

    def test_select_team_that_does_not_change_the_label_stops_and_does_not_repeat(self):
        phone = E.stone_run()
        phone.add('prep', 'tap', E.TEAM_ICON, 'prep')
        r = run(self, phone, team='1-28', plan=None, args=['--no-sheet', '--select-team', '436,852'])
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertEqual(r.inputs, [('tap', 600, 1062), ('tap', 436, 852)])
        self.assertIn('NOT repeated', r.stop_lines[0])

    def test_a_plan_for_another_team_is_refused_before_any_input(self):
        r = run(self, E.stone_run(), team='1-28')
        self.assertEqual((r.code, r.inputs), (SE.EXIT_SHEET, []))
        self.assertIn('is made for team 1-29, not for --team 1-28', r.stop_lines[0])

    def test_an_incomplete_profile_stops_without_the_flag_of_the_commander(self):
        r = run(self, E.stone_run(), defaults=False)   # review 95 L7: refused in step 0, no input
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn('is incomplete', r.stop_lines[0])


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class HelperStops(unittest.TestCase):
    def test_no_listed_helper_names_the_offered_ones(self):
        r = run(self, E.stone_run(), helper_name='不存在 ‧ 某張卡')
        self.assertEqual(r.code, SE.EXIT_STOP)
        line = r.stop_lines[0]
        self.assertTrue(line.startswith('STOP step 4 helper: no listed helper is one of'), line)
        self.assertIn('official: 公主·夜刀神十香', line)
        self.assertIn('official: 夢·時崎狂三', line)
        self.assertIn('Player', line)
        kinds = [i[0] for i in r.inputs]
        self.assertEqual(kinds[:2], ['tap', 'tap'])
        self.assertEqual(set(kinds[2:]), {'swipe'}, 'only the list scroll after the helper slot: no row, no 選擇')
        self.assertNotIn(('tap', 676, 1512), r.inputs)

    def test_a_scroll_that_skips_rows_is_not_trusted(self):
        r = run(self, E.stone_run(pages=('helper_h0', 'helper_s2')))
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertIn('the scroll of the helper list is not verified', r.stop_lines[0])
        self.assertEqual([i[0] for i in r.inputs], ['tap', 'tap', 'swipe'])

    def test_a_dialog_name_that_is_not_the_wanted_helper_stops_before_the_select_tap(self):
        phone = E.stone_run()
        phone.screens['dialog'] = [E.load_frame('helper_dialog', E.edit('helper_dialog', {'公主·夜刀神十香': '夢魘·時崎狂三'}))]
        r = run(self, phone)
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertEqual(len(r.inputs), 4)   # row, slot, scroll, helper row: no 選擇
        self.assertIn('is not one of', r.stop_lines[0])
        self.assertIn('ONE tap was sent, the dialog may still be open', r.stop_lines[0])
        self.assertNotIn(('tap', 676, 1512), r.inputs)

    def test_a_slot_that_does_not_show_the_helper_stops_before_the_stage_reading(self):
        r = run(self, E.stone_run(prep_after_select='prep_1_29'))   # 選擇 was tapped but the slot is still empty
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertIn('does not show the face of 公主·夜刀神十香', r.stop_lines[0])
        self.assertEqual(r.walked, [])

    def test_a_listed_helper_is_taken_only_after_its_own_dialog_name_reads(self):
        r = run(self, E.stone_run())
        self.assertEqual(r.code, 0, r.text)
        self.assertLess([i for i in r.inputs].index(('tap', 540, 1161)), [i for i in r.inputs].index(('tap', 676, 1512)))


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class ReadingAndSheet(unittest.TestCase):
    def test_a_blocking_stage_reading_stops_the_entry(self):
        r = run(self, E.stone_run(), walk='blocking', args=['--confirm'])
        self.assertEqual(r.code, SE.EXIT_READING)
        self.assertIn('BLOCKING', r.stop_lines[0])
        self.assertIn('--clear-block WAVE', r.stop_lines[0])
        self.assertNotIn('--resume', r.stop_lines[0])
        self.assertEqual(r.confirm_taps(), [])

    def test_entries_that_need_a_look_stop_the_entry(self):
        r = run(self, E.stone_run(), walk='look', args=['--confirm'])
        self.assertEqual(r.code, SE.EXIT_READING)
        self.assertIn('1 entries that need a look', r.stop_lines[0])
        self.assertIn('start again with --reading FILE', r.stop_lines[0])
        self.assertNotIn('--resume', r.stop_lines[0])
        self.assertEqual(r.confirm_taps(), [])

    def test_a_refused_sheet_stops_the_entry_after_the_reading(self):
        data = reading(titles={3: ['一個新技能']})
        r = run(self, E.stone_run(), walk=data, args=['--confirm'])
        self.assertEqual(r.code, SE.EXIT_SHEET)
        line = r.stop_lines[0]
        self.assertTrue(line.startswith('STOP step 6 sheet: the play sheet is refused with the stage reading'), line)
        self.assertIn('一個新技能', line)
        self.assertEqual(r.confirm_taps(), [])
        self.assertTrue((r.out / 'sheet-check.txt').is_file())

    def test_a_sheet_that_is_refused_before_any_input_costs_no_input(self):
        r = run(self, E.stone_run(), plan='forged-witch')   # two unknowns that can kill, no words of the user
        self.assertEqual((r.code, r.inputs), (SE.EXIT_SHEET, []))
        self.assertIn('is refused before any input', r.stop_lines[0])
        self.assertTrue(r.stop_lines[0].startswith('STOP step 0 plan:'))

    def test_a_plan_without_a_sheet_needs_no_sheet(self):
        r = run(self, E.stone_run(), plan='relic-dark')
        self.assertEqual((r.code, r.inputs), (SE.EXIT_SHEET, []))
        self.assertIn('has no sheet', r.stop_lines[0])

    def test_a_corrected_reading_file_replaces_the_walk_in_a_new_folder(self):
        first = run(self, E.stone_run(), walk='look')
        self.assertEqual(first.code, SE.EXIT_READING)
        fixed = Path(_PLANS.name) / 'corrected.json'
        fixed.write_text(json.dumps(reading(stage=STAGE)), encoding='utf-8')
        second = run(self, E.stone_run(), args=['--reading', str(fixed), '--confirm'])
        self.assertEqual(second.code, 0, second.text)
        self.assertEqual(second.walked, [], 'no walk with --reading')
        self.assertEqual(len(second.confirm_taps()), 1)
        other = Path(_PLANS.name) / 'other.json'
        other.write_text(json.dumps(reading(stage='遙古獸鳴‧水')), encoding='utf-8')
        third = run(self, E.stone_run(), args=['--reading', str(other)])
        self.assertEqual(third.code, SE.EXIT_READING)
        self.assertIn('is for', third.stop_lines[0])

    def test_review95_m2_there_is_no_resume_and_a_used_folder_is_refused(self):
        first = run(self, E.stone_run())
        self.assertEqual(first.code, 0, first.text)
        with self.assertRaises(SystemExit):   # argparse error: exit 2, before any input
            phone = E.stone_run()
            with contextlib.redirect_stderr(io.StringIO()):
                SE.main(['--out', str(first.out), '--stage', STAGE, '--stamina', '15', '--fee', '200000', '--team', '1-29', '--helper', HELPER, '--members-by-eye', '--no-sheet', '--confirm'],
                        device=phone, eyes=SE.Eyes(helper.Gallery([], 'test')), sleep=lambda s: None, wait=ZERO)
        self.assertEqual(phone.inputs, [])
        for name in ('--resume', '--clear-block'):
            with self.assertRaises(SystemExit):
                with contextlib.redirect_stderr(io.StringIO()):
                    SE.build_parser().parse_args(['--out', 'x', '--stage', 'a', '--stamina', '1', '--fee', '0', '--team', '1-29', '--helper', 'b', name, 'x'])

    def test_review95_m2_the_state_is_marked_after_the_entry(self):
        r = run(self, E.stone_run(), args=['--confirm'])
        saved = json.loads((r.out / 'entry.json').read_text(encoding='utf-8'))
        self.assertTrue(saved['state']['entered'])

    def test_review95_l1_the_exit_code_of_the_walk_is_kept(self):
        for code, want in ((4, SE.EXIT_LIMIT), (5, SE.EXIT_NOT_READY), (3, SE.EXIT_STOP)):
            run_ = run(self, E.stone_run(), walk_code=code)
            self.assertEqual(run_.code, want, code)
            self.assertEqual(len(run_.stop_lines), 1)


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class AfterConfirm(unittest.TestCase):
    def test_a_dialog_after_confirm_stops_and_sends_nothing_more(self):
        r = run(self, E.stone_run(after_confirm=('bag_dialog',)), args=['--confirm'])
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertEqual(len(r.confirm_taps()), 1)
        self.assertEqual(r.inputs[-1], ('tap', 884, 2234), 'the confirm tap is the last input')
        self.assertIn('a dialog after 確定', r.stop_lines[0])
        self.assertIn('背包上限已', r.stop_lines[0])
        self.assertNotIn('SUMMARY', r.text)

    def test_a_battle_that_never_comes_stops(self):
        r = run(self, E.stone_run(after_confirm=('loading',)), args=['--confirm'])
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertIn('did not come up', r.stop_lines[0])
        self.assertEqual(len(r.confirm_taps()), 1)

    def test_the_enter_screen_again_means_the_tap_did_not_take(self):
        r = run(self, E.stone_run(after_confirm=('prep_helper',)), args=['--confirm'])
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertIn('not the battle', r.stop_lines[0])
        self.assertEqual(len(r.confirm_taps()), 1)

    def test_a_last_look_that_finds_something_else_sends_no_enter_tap(self):
        """The frame of 戰鬥準備 right before 確定 is read again: another team label, another stage name flag, changed coins."""
        for what, edit, word in (('team', {'隧伍 1 - 29': '隧伍 1 - 28'}, 'team label 1-28, expected 1-29'),
                                 ('stage', {'遥古獸·木': '遥古獸·水'}, 'stage name flag'),
                                 ('coins', {MF.COINS: '12,000,000'}, 'coins 12000000')):
            phone = E.stone_run()
            phone.screens['prep_info'] = [E.load_frame('prep_info', E.edit('prep_info', edit))]
            r = run(self, phone, args=['--confirm'])
            self.assertEqual(r.code, SE.EXIT_STOP, what)
            self.assertEqual(r.confirm_taps(), [], what)
            self.assertIn('last look before 確定', r.stop_lines[0], what)
            self.assertIn(word, r.stop_lines[0], what)


def moving(name, count=4):
    """Frames of the screen NAME that all differ from each other in the middle (a battle that moves): the two-equal-captures rule can never hold for them."""
    import numpy as np
    base = E.load_frame(name)
    rng = np.random.default_rng(95)
    out = []
    for _ in range(count):
        f = base.copy().view(E.MetaFrame)
        f.meta = base.meta
        f[400:1600] = rng.integers(0, 255, f[400:1600].shape, dtype=np.uint8)
        out.append(f)
    return out


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class Round2(unittest.TestCase):
    """Review 95 round 1: M1 to M8 and the Lows that were fixed."""

    # ---- M1
    def test_m1_a_battle_that_moves_after_the_enter_tap_is_not_a_stop(self):
        phone = E.stone_run()
        phone.screens['after'] = [E.load_frame('loading')] + moving('battle')
        r = run(self, phone, args=['--confirm'])
        self.assertEqual(r.code, 0, r.text)
        self.assertIn('BATTLE the first wave', r.text)
        self.assertIn('entered=yes', r.text)
        self.assertEqual(len(r.confirm_taps()), 1)
        self.assertIn('not looked at by the tool', r.taps_log)

    # ---- M3
    def test_m3_the_members_must_be_looked_at_by_the_operator(self):
        r = run(self, E.stone_run(), members=False)
        self.assertEqual((r.code, r.inputs), (SE.EXIT_USAGE, []))
        self.assertIn('--members-by-eye', r.stop_lines[0])
        ok = run(self, E.stone_run())
        self.assertIn('members_2_to_5=by_eye', ok.text)
        self.assertIn('FLAGS', ok.text)

    # ---- M4
    def rows(self, *marks):
        return [helper.Row(index=i, y=268 + 211 * i, complete=True, owner='Player' + str(i), mark=m, mark_source='badge', card='11327', card_name='公主 ‧ 夜刀神十香', via='portrait')
                for i, m in enumerate(marks)]

    def entry(self, require, prefer='official,friend,guild'):
        import argparse
        a = argparse.Namespace(require_official=require, out='unused')
        e = SE.Entry(a, None, None)
        e.helpers = [HELPER]
        e.prefer = prefer.split(',')
        return e

    def test_m4_require_official_makes_the_official_row_the_only_candidate(self):
        rows = self.rows('friend', 'guild', 'official')
        self.assertEqual([r.mark for r in self.entry(False).candidates(rows)], ['official', 'friend', 'guild'])
        self.assertEqual([r.mark for r in self.entry(True).candidates(rows)], ['official'])
        self.assertEqual(self.entry(True).candidates(self.rows('friend', 'guild', 'unknown')), [])

    def test_m4_a_player_dialog_is_refused_with_require_official(self):
        boxes = E.edit('helper_dialog', {})
        boxes.append(['UID:1234', 0.9, 400, 1450])
        phone = E.stone_run()
        phone.screens['dialog'] = [E.load_frame('helper_dialog', boxes)]
        r = run(self, phone, args=['--require-official'])
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertIn('shows a player (UID)', r.stop_lines[0])
        self.assertNotIn(('tap', 676, 1512), r.inputs)
        phone = E.stone_run()
        phone.screens['dialog'] = [E.load_frame('helper_dialog', boxes)]
        r = run(self, phone)
        self.assertEqual(r.code, 0, r.text)
        self.assertIn('helper_mark=player', r.text)
        r = run(self, E.stone_run(), args=['--require-official'])
        self.assertEqual(r.code, 0, r.text)
        self.assertIn('helper_mark=official', r.text)

    # ---- M5
    def test_m5_a_substituted_glyph_is_another_name(self):
        self.assertFalse(SE.name_reads('光之異界龍', '暗之異界龍'))
        self.assertFalse(SE.name_reads('光之異界龍', '暗之異界龍', 3))
        self.assertFalse(SE.name_reads('雙生夜言者 ‧ 妍希', '雙生聖言者 ‧ 妍希'))
        self.assertTrue(SE.name_reads('遥古獸·木', '遙古獸鳴‧木', SE.ROW_DROPS('遙古獸鳴‧木')), 'a dropped glyph still reads')

    # ---- M6
    def test_m6_the_plan_is_bound_to_the_stage(self):
        r = run(self, E.stone_run(), bind=False)   # the shipped diva-hell: another stage, 50 stamina, no fee
        self.assertEqual((r.code, r.inputs), (SE.EXIT_SHEET, []))
        self.assertIn('is for 心動之約 > 古神遺跡 > 為歌姬獻上喝采 > 地獄級, not for the stage', r.stop_lines[0])
        plan = json.loads(Path(bound_plan('diva-hell')).read_text(encoding='utf-8'))
        for what, edit, word in (('stamina', dict(cost=dict(stamina=50, coins=200000, tickets=0)), 'costs stamina 50'),
                                 ('fee', dict(cost=dict(stamina=15, coins=0, tickets=0)), 'and 0 coins'),
                                 ('name', dict(path=['心動之約', '古神遺跡', '另一個關卡']), 'not for the stage')):
            path = Path(_PLANS.name) / f'm6-{what}.json'
            path.write_text(json.dumps(dict(plan, **edit), ensure_ascii=False), encoding='utf-8')
            r = run(self, E.stone_run(), plan=str(path), bind=False)
            self.assertEqual((r.code, r.inputs), (SE.EXIT_SHEET, []), what)
            self.assertIn(word, r.stop_lines[0], what)
        r = run(self, E.stone_run(), args=['--level', '地獄級'])
        self.assertEqual((r.code, r.inputs), (SE.EXIT_SHEET, []))
        self.assertIn('not for the level', r.stop_lines[0])

    # ---- M7
    def test_m7_the_enter_tap_needs_the_same_pixels_as_the_last_look(self):
        import numpy as np
        a = E.load_frame('prep_info')
        b = a.copy().view(E.MetaFrame)
        b.meta = a.meta
        b[1000:1400, 100:900] = np.random.default_rng(7).integers(0, 255, b[1000:1400, 100:900].shape, dtype=np.uint8)   # something changed after the OCR read
        phone = E.stone_run()
        phone.screens['prep_info'] = [a, a, b, b, b, b]
        phone.autoplay.add('prep_info')
        r = run(self, phone, args=['--confirm'])
        self.assertEqual(r.code, SE.EXIT_STOP, r.text)
        self.assertEqual(r.confirm_taps(), [])
        self.assertIn('the confirm at 884,2234 is not in the fresh frame', r.stop_lines[0])

    def test_m7_the_enter_tap_has_the_1_2_second_rule_and_the_other_taps_a_send_age(self):
        import stage_info
        old = stage_info.MAX_AGE
        stage_info.MAX_AGE = 0.0
        try:
            r = run(self, E.stone_run(), args=['--confirm'])
        finally:
            stage_info.MAX_AGE = old
        self.assertEqual(r.code, SE.EXIT_LIMIT, r.text)
        self.assertEqual(r.confirm_taps(), [])
        self.assertIn('capture takes longer than 0.0 s', r.stop_lines[0])
        old = SE.EntryPilot.send_age
        SE.EntryPilot.send_age = 0.0
        try:
            r = run(self, E.stone_run())
        finally:
            SE.EntryPilot.send_age = old
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn('old at the moment of the input', r.stop_lines[0])
        self.assertEqual(SE.EntryPilot.send_age, 6.0)

    def test_m7_the_ocr_checks_come_before_the_capture_of_the_tap(self):
        order = []
        phone = E.stone_run()
        original = SE.Entry.prep_problems

        def spy(self, frame):
            order.append(('ocr', len(phone.inputs)))
            return original(self, frame)
        SE.Entry.prep_problems = spy
        try:
            r = run(self, phone, args=['--confirm'])
        finally:
            SE.Entry.prep_problems = original
        self.assertEqual(r.code, 0, r.text)
        self.assertEqual(order, [('ocr', 5)], 'one slow OCR read, before the 確定 input; the tap itself only compares pixels')

    # ---- Lows
    def test_l3_no_sheet_is_said_at_the_start_and_on_the_ready_line(self):
        r = run(self, E.stone_run(), plan=None, args=['--no-sheet'])
        self.assertLess(r.text.index('NO SHEET: --no-sheet was given'), r.text.index('ROW '))
        self.assertTrue([l for l in r.lines if l.startswith('READY') and 'NO SHEET' in l], r.text)

    def test_l4_the_level_is_an_exact_text(self):
        boxes = E.edit('stage_list', {})
        boxes.append(['Lv. 10', 0.9, 700, 1100])
        phone = E.stone_run()
        phone.screens['stage_list'] = [E.load_frame('stage_list', boxes)]
        r = run(self, phone, plan=None, args=['--no-sheet', '--level', 'Lv. 1'])
        self.assertEqual((r.code, r.inputs), (SE.EXIT_STOP, []))
        self.assertIn("level 'Lv. 1' is not on the row", r.stop_lines[0])

    def test_l5_ready_includes_the_last_look(self):
        phone = E.stone_run()
        phone.screens['prep_info'] = [E.load_frame('prep_info', E.edit('prep_info', {'隧伍 1 - 29': '隧伍 1 - 28'}))]
        r = run(self, phone)   # no --confirm
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertIn('last look before 確定', r.stop_lines[0])
        self.assertFalse([l for l in r.lines if l.startswith('READY')])

    def test_l8_select_team_is_for_a_wrong_label_only(self):
        phone = E.stone_run()
        phone.screens['prep'] = [E.load_frame('prep_1_29', E.edit('prep_1_29', {'輕柔化厄': '另一個隊長技'}))]
        phone.add('prep', 'tap', E.TEAM_ICON, 'prep')
        r = run(self, phone, args=['--select-team', '436,852'])
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertEqual(r.inputs, [('tap', 600, 1062)], 'the label is right: no team icon is tapped')
        self.assertIn('leader skill', r.stop_lines[0])

    def test_l9_the_page_limit(self):
        self.assertEqual(SE.MAX_SCROLLS, 10)


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class Round3(unittest.TestCase):
    """Review 95 round 2: N1 (a helper row of a player can be opened) and N2 (the hand input is named and printed)."""

    def player_run(self, page, prefer):
        """The recorded page PAGE (friends: helper_h0, guild: helper_s4) is the first page; the gallery names the card of the first complete row (a stand-in for a gallery that knows the card)."""
        original = SE.names_of
        marks = []

        def names(row):
            if row.index == 0 and row.mark in ('friend', 'guild') and row.complete:
                marks.append(row.mark)
                return [HELPER]
            return original(row)
        phone = E.stone_run(pages=(page, 'helper_s6'))
        boxes = E.edit('helper_dialog', {})
        boxes.append(['UID:1234', 0.9, 400, 1450])
        phone.screens['dialog'] = [E.load_frame('helper_dialog', boxes)]
        phone.add('helper', 'tap', (300, 200, 800, 700), 'dialog', when=lambda p: p.frame_index == 0)
        SE.names_of = names
        try:
            r = run(self, phone, args=['--prefer', prefer])
        finally:
            SE.names_of = original
        return r, marks

    def test_n1_a_friend_row_is_opened_and_the_dialog_decides(self):
        r, marks = self.player_run('helper_h0', 'friend,guild,official')
        self.assertEqual(r.code, 0, r.text)
        self.assertEqual(marks[:1], ['friend'])
        self.assertIn('helper row 0: friend', r.taps_log)
        self.assertIn(('tap', 540, 264), r.inputs)   # the row tap: badge y 214 + 50
        self.assertIn('helper_mark=player', r.text)
        self.assertEqual(len(r.confirm_taps()), 0)

    def test_n1_a_guild_row_is_opened_and_the_dialog_decides(self):
        r, marks = self.player_run('helper_s4', 'guild,friend,official')
        self.assertEqual(r.code, 0, r.text)
        self.assertEqual(marks[:1], ['guild'])
        self.assertIn('helper row 0: guild', r.taps_log)
        self.assertIn('helper_mark=player', r.text)

    def test_n1_the_dialog_name_still_decides_for_a_player_row(self):
        original = SE.names_of
        SE.names_of = lambda row: [HELPER] if row.index == 0 and row.mark == 'friend' else original(row)
        try:
            phone = E.stone_run(pages=('helper_h0', 'helper_s6'))
            phone.screens['dialog'] = [E.load_frame('helper_dialog', E.edit('helper_dialog', {'公主·夜刀神十香': '夢魘·時崎狂三'}))]
            phone.add('helper', 'tap', (300, 200, 800, 700), 'dialog', when=lambda p: p.frame_index == 0)
            r = run(self, phone, args=['--prefer', 'friend,guild,official'])
        finally:
            SE.names_of = original
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertIn('is not one of', r.stop_lines[0])
        self.assertNotIn(('tap', 676, 1512), r.inputs)

    def test_n1_the_row_guard_wants_a_helper_row_with_the_same_text_at_the_same_place(self):
        eyes = SE.Eyes(helper.Gallery([], 'test'))
        entry = SE.Entry(__import__('argparse').Namespace(out='unused', require_official=False), None, eyes)
        view = helper.read_view(E.load_frame('helper_h0'), eyes)
        row = view.rows[0]
        self.assertTrue(entry.row_is_here(E.load_frame('helper_h0'), row), 'the page that it was read on')
        self.assertFalse(entry.row_is_here(E.load_frame('helper_s5'), row), 'another page: another text on that line')
        boxes = [b for b in E.edit('helper_h0', {}) if not (abs(b[3] - row.y) < 30 and b[2] >= 700)]
        self.assertFalse(entry.row_is_here(E.load_frame('helper_h0', boxes), row), 'no badge: not a helper row')

    def test_n2_ready_prints_the_hand_input_and_nothing_sends_it(self):
        r = run(self, E.stone_run())
        hand = [l for l in r.lines if l.startswith('HAND INPUT')]
        self.assertEqual(len(hand), 1, r.text)
        self.assertIn('round back arrow', hand[0])
        self.assertIn('108,293', hand[0])
        self.assertIn('Never tap 確定 by hand, never use enter.sh', hand[0])
        self.assertNotIn(('tap', 108, 293), r.inputs)
        doc = (Path(SE.__file__).parent.parent / 'ENTER-A-STAGE.md').read_text(encoding='utf-8')
        for word in ('## Hand inputs (the only ones)', '108,293', 'enter.sh', '確定 by hand'):
            self.assertIn(word, doc)

    def test_n2_a_stop_on_the_stage_reading_prints_it_and_a_stop_before_does_not(self):
        r = run(self, E.stone_run(), walk='look')
        self.assertEqual(r.code, SE.EXIT_READING)
        self.assertEqual(len([l for l in r.lines if l.startswith('HAND INPUT')]), 1, r.text)
        self.assertEqual(len(r.stop_lines), 1)
        r = run(self, E.stone_run(after_row='bag_dialog'))   # a dialog: the user's to close, no hand input of the operator
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertFalse([l for l in r.lines if l.startswith('HAND INPUT')])
        r = run(self, E.stone_run(after_confirm=('bag_dialog',)), args=['--confirm'])   # after 確定 the entry was sent: no way back to offer
        self.assertFalse([l for l in r.lines if l.startswith('HAND INPUT')])


@unittest.skipUnless(HAVE, 'local screenshot archive of the stone run not present (set TOS_SHOTS)')
class Screens(unittest.TestCase):
    def test_a_broken_reading_is_a_stop_line_and_not_a_traceback(self):
        phone = E.stone_run()
        original = phone.capture
        count = []

        def broken():
            count.append(1)
            if len(count) > 6:
                raise OSError('the capture failed')
            return original()
        phone.capture = broken
        r = run(self, phone)
        self.assertEqual(r.code, SE.EXIT_STOP)
        self.assertEqual(len(r.stop_lines), 1)
        self.assertIn('internal error OSError', r.stop_lines[0])
        self.assertNotIn('Traceback', r.text)

    def test_every_recorded_frame_is_known_for_what_it_is(self):
        phone = E.stone_run()
        with tempfile.TemporaryDirectory() as tmp:
            pilot = SE.EntryPilot(phone, tmp, SE.Eyes(helper.Gallery([], 'test')))
            try:
                got = {name: pilot.classify(E.load_frame(name))[0] for name in MF.FRAMES}
            finally:
                pilot.close()
        self.assertEqual(got, {
            'stage_list': 'stage_list', 'bag_dialog': 'dialog', 'prep_1_28': 'prep_team', 'prep_1_29': 'prep_team',
            'helper_h0': 'helper_list', 'helper_s2': 'helper_list', 'helper_s4': 'helper_list', 'helper_s5': 'helper_list', 'helper_s6': 'helper_list',
            'helper_dialog': 'helper_dialog', 'prep_helper': 'prep_team', 'prep_info': 'prep_info', 'loading': 'loading', 'battle': 'battle'})

    def test_the_face_of_the_dialog_is_in_the_slot_and_not_in_the_others(self):
        dialog, prep = E.load_frame('helper_dialog'), E.load_frame('prep_helper')
        face = SE.face_of(dialog, 941)
        self.assertGreaterEqual(SE.face_score(face, prep), 0.9)
        self.assertLess(SE.face_score(face, E.load_frame('prep_1_29')), SE.FACE_MIN)   # the empty slot
        # the leader slot (another character) is no match either
        x1, y1, x2, y2 = helper.HELPER_SLOT
        leader = prep.copy()
        leader[y1:y2, x1:x2] = prep[450:606, 20:20 + (x2 - x1)]
        self.assertLess(SE.face_score(face, leader), SE.FACE_MIN)


@unittest.skipUnless(HAVE and any((Path(helper.main_folder()) / 'phone' / 'datasets').glob('cards-export-*/inventory.csv')), 'card gallery not present')
class WithTheRealGallery(unittest.TestCase):
    def test_the_leader_portrait_of_team_1_28_is_read_by_picture(self):
        import team_profile
        gallery = helper.Gallery.load(None)
        eyes = SE.Eyes(gallery)
        seen = team_profile.observe_frame(E.load_frame('prep_1_28'), eyes)
        result = team_profile.check_observed(team_profile.resolve('1-28', allow_incomplete=True), seen)
        self.assertTrue(result['ok'], result['lines'])
        self.assertEqual(result['checks']['leader_portrait'][0], 'ok', result['lines'])
        wrong = team_profile.check_observed(team_profile.resolve('1-28', allow_incomplete=True), team_profile.observe_frame(E.load_frame('prep_1_29'), eyes))
        self.assertFalse(wrong['ok'])


class Guard(unittest.TestCase):
    """Pure: no frame needed."""

    def test_no_tap_on_a_dialog_or_an_unknown_screen_or_the_battle(self):
        for screen in ('dialog', 'unknown', 'battle', 'loading', 'wave_panel', 'overview', 'team_tab'):
            for kind in ('row', 'helper_slot', 'confirm', 'select', 'helper_row', 'tab_team', 'team_icon'):
                self.assertIn('no tap', SE.EntryGuard.tap(screen, kind, 884, 2234) or '', (screen, kind))

    def test_the_confirm_point_is_allowed_only_on_the_prep_screens(self):
        self.assertIsNone(SE.EntryGuard.tap('prep_team', 'confirm', *SE.CONFIRM_TAP))
        self.assertIsNone(SE.EntryGuard.tap('prep_info', 'confirm', *SE.CONFIRM_TAP))
        for screen in ('stage_list', 'helper_list', 'helper_dialog'):
            self.assertIsNotNone(SE.EntryGuard.tap(screen, 'confirm', *SE.CONFIRM_TAP), screen)
        self.assertIsNotNone(SE.EntryGuard.tap('prep_team', 'confirm', 884, 1500))   # not the place of 確定

    def test_the_other_kinds_stay_in_their_boxes(self):
        self.assertIsNone(SE.EntryGuard.tap('stage_list', 'row', 600, 1640))
        self.assertIsNotNone(SE.EntryGuard.tap('stage_list', 'row', 600, 2200))   # the bottom bar
        self.assertIsNotNone(SE.EntryGuard.tap('stage_list', 'helper_slot', 965, 560))
        self.assertIsNone(SE.EntryGuard.tap('prep_team', 'helper_slot', *SE.HELPER_SLOT_TAP))
        self.assertIsNotNone(SE.EntryGuard.tap('helper_list', 'helper_row', 540, 2200))   # the tab bar 招募傭兵
        self.assertIsNone(SE.EntryGuard.tap('helper_dialog', 'select', 676, 1512))
        self.assertIsNotNone(SE.EntryGuard.tap('helper_dialog', 'select', 396, 1512))   # 個人紀錄

    def test_swipes_only_in_the_helper_list(self):
        self.assertIsNone(SE.EntryGuard.swipe('helper_list', *helper.SWIPE[:4]))
        for screen in ('stage_list', 'prep_team', 'dialog', 'helper_dialog', 'unknown'):
            self.assertIsNotNone(SE.EntryGuard.swipe(screen, *helper.SWIPE[:4]), screen)
        self.assertIsNotNone(SE.EntryGuard.swipe('helper_list', 540, 1000, 540, 980))   # a tap, not a swipe

    def test_the_confirm_tap_is_in_one_place_of_the_code(self):
        self.assertEqual(len(re.findall(r"\.tap\('confirm'|self\.tap\('confirm'", SRC)), 1)
        self.assertEqual(SRC.count('def press_confirm'), 1)
        self.assertEqual(len(re.findall(r'press_confirm\(', SRC)), 2)   # the definition and its one call (step 7, behind --confirm)
        self.assertEqual(len(re.findall(r'CONFIRM_TAP', SRC)), 2)   # the constant and the one tap

    def test_no_key_event_no_refill_no_purchase_in_the_code(self):
        for word in ('keyevent', 'KEYCODE', 'input_key', 'input keyevent'):
            self.assertNotIn(word, SRC, word)
        self.assertEqual(len(re.findall(r'\.dev\.(tap|swipe)|device\.(tap|swipe)', SRC)), 0, 'every input goes through Pilot')


class Reading(unittest.TestCase):
    def test_name_reads(self):
        self.assertTrue(SE.name_reads('遥古獸·木', '遙古獸鳴‧木'))
        self.assertFalse(SE.name_reads('遥古獸·水', '遙古獸鳴‧木'))
        self.assertTrue(SE.name_reads('公主·夜刀神十香', '公主 ‧ 夜刀神十香'))
        self.assertFalse(SE.name_reads('夜刀神十香', '公主 ‧ 夜刀神十香'), 'a helper name allows one dropped glyph, not two')
        self.assertTrue(SE.name_reads('引英靈魂', '引領英靈戰魂', SE.ROW_DROPS('引領英靈戰魂')), 'the OCR dropped two glyphs of the stage name on 2026-12-17')
        self.assertFalse(SE.name_reads('引英靈魂', '引領英靈戰魂'))
        self.assertFalse(SE.name_reads('', 'x'))

    def test_the_fixture_holds_no_account_and_no_other_player(self):
        data = json.loads(E.BOXES.read_text(encoding='utf-8'))
        self.assertEqual(MF.leaks(data), [])
        # the check itself works: an unsanitized name and unsanitized coins are found
        dirty = {'helper_s5': dict(boxes=[['SomeOtherPlayer', 0.9, 400, 738]]), 'stage_list': dict(boxes=[['987,654,321', 0.9, 827, 86], ['SomeAccount', 0.9, 218, 84]])}
        self.assertEqual(len(MF.leaks(dirty)), 3)

    def test_one_line_per_stop(self):
        # the stop line is one line (no line break) and says the step: checked on the stops above through `stop_lines`; here the format itself
        self.assertNotIn('\\n', re.findall(r"line = f'STOP step[^']*'", SRC)[0])


if __name__ == '__main__':
    unittest.main()
