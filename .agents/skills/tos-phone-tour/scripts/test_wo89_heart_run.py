"""Work order 89, item 10: heart_run.py, the operator loop for a repeat run of the 心動值 stages.

Replay-proven on the recorded run of 2026-12-15 (main folder phone/screenshots/gods-night/b: plans mN.plan, taptest mN.taptest, reference frames; read only; the replay
tests are skipped when they are not there). NOT phone-proven: the live loop (--play) was never run on a phone or on a fake phone with a real stage; its pure parts are tested here.
"""
import io
import re
import os
from contextlib import redirect_stderr
from pathlib import Path
import subprocess as sp
import sys
import unittest

import cv2

import ocr_cache

ocr_cache.install()   # the OCR model output of the gauge frames is replayed from fixtures/ocr-cache.json

import heart_run as hr
import stage_plan

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def main_shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'gods-night' / 'b').is_dir()), None)


SHOTS = main_shots()
B = SHOTS / 'gods-night' / 'b' if SHOTS else None
# Work order 94 round 2: the plan holds the main line of run 4 (2026-12-16, m150 to m163: 十香 launches on W1 to W3 only, touch-route and 100 steps from W4, 最後之劍 on BOSS bar 2). The first six moves of
# run 4 were planned with 120 steps (the 100-step rule came after m156). Issue #163: from W2 move 2 to W3 the plan holds the line of runs 5 to 7 (touch-route, 100 steps): RUNS_5_TO_7 are their first seven moves.
DIVA = '1.1=150,2.1=151,2.2=152,2.3=153,2.4=154,3.1=155,4.1=157,5.1=158,5.2=159,6.1=160,6.2=161,7.1=162,7.2=163'
DIVA_100 = '5.1=158,5.2=159,6.1=160,6.2=161,7.1=162,7.2=163'   # the moves of run 4 that already used 100 steps and the farm of the main line: no difference at all
RUNS_5_TO_7 = [f'1.1={n},2.1={n + 1},2.2={n + 2},2.3={n + 3},2.4={n + 4},3.1={n + 5},4.1={n + 6}' for n in (170, 190, 210)]
# m157 (W4) is the SECOND try of run 4 (after m156 had charged slots 1 and 2): it farmed 5:70. The plan carries the fresh start of runs 5 to 7 (0:34,1:34,5:22): the one difference of run 4.
GODS = '1.1=31,2.1=33,3.1=34,3.2=36,5.1=38,6.1=39,6.2=40,8.1=42,9.1=43,9.3=45'


def pairs(text):
    return [(int(a), int(b), int(n)) for a, b, n in (item.replace('=', '.').split('.') for item in text.split(','))]


class Pure(unittest.TestCase):
    def setUp(self):
        self.plan = hr.load_plan('diva-hell')

    def test_the_plan_is_found_by_id_and_by_path(self):
        self.assertEqual(self.plan['id'], 'diva-hell')
        self.assertEqual(hr.load_plan(stage_plan.PLANS / 'diva-hell.json')['id'], 'diva-hell')
        self.assertEqual(len(hr.all_moves(self.plan)), 14)   # work order 94 round 2: the main line has W5 and W6 in two moves and BOSS bar 2 as the cast of 最後之劍

    def test_planner_flags_carry_the_bank_and_the_target_of_the_move(self):
        wave = self.plan['waves'][1]
        move = wave['heart']['moves'][0]   # W2 bar 1: 聖潔約會 first, the bank 200/200/100
        flags = hr.planner_flags(self.plan, wave, move)
        self.assertIn('--touch-two-phase', flags)
        self.assertIn('--touch-hearts=0:200,1:200,5:100', flags)
        self.assertIn('--touch-target=100', flags)
        self.assertIn('--touch-steps=100', flags)   # the routes of the main line are at most 100 steps
        self.assertIn('--first-combos=3+', flags)
        passed = hr.planner_flags(self.plan, wave, move, (0, 120, 105))   # the operator passes the hearts he sees
        self.assertIn('--touch-hearts=0:0,1:120,5:105', passed)
        flags = hr.planner_flags(self.plan, wave, wave['heart']['moves'][2])   # W2 bar 2 (issue #163): the bank that the move before left, and the columns of runs 5 to 7
        self.assertEqual([f for f in flags if f.startswith(('--touch-route', '--touch-two-phase', '--touch-have', '--touch-cols'))], ['--touch-route', '--touch-have=0:0,1:100,5:45', '--touch-cols=0:34,5:22'])

    def test_a_touch_route_move_swaps_the_mode_and_keeps_no_two_phase_flag(self):
        wave = self.plan['waves'][4]
        flags = hr.planner_flags(self.plan, wave, wave['heart']['moves'][0])
        self.assertIn('--touch-route', flags)
        self.assertNotIn('--touch-two-phase', flags)
        self.assertTrue(any(f.startswith('--touch-have=') for f in flags))

    def test_drag_flags_name_the_launch_order_and_the_tap_window(self):
        wave = self.plan['waves'][5]   # W6: 十香 does not launch (main line) and the one-group window
        self.assertEqual(hr.drag_flags(wave['heart']['moves'][0]), ['--launch-slots', '1,2', '--launch-min-groups', '1', '--tap-short-max', '3'])
        self.assertEqual(hr.drag_flags(self.plan['waves'][3]['heart']['moves'][0]), ['--launch-slots', '1,2'])

    def test_the_instruction_says_the_casts_in_order_the_hearts_and_the_hand_reasons(self):
        text = hr.instruction(self.plan, 6, 1)
        self.assertLess(text.index('數據解析'), text.index('鏖殺公'))
        self.assertIn('plain LIGHT rune', text)
        self.assertIn('launch slots in order: 1,2', text)
        self.assertNotIn('[KILLS]', text)   # the first of the two W6 moves leaves about 30%
        self.assertIn('[KILLS]', hr.instruction(self.plan, 6, 2))
        self.assertIn('wait: a fresh capture must show the board that the cast makes', text)
        self.assertIn('HAND:', hr.instruction(self.plan, 1, 1))   # W1: the position frames
        self.assertIn('no cast', hr.instruction(self.plan, 4, 1))

    def test_variants_of_the_random_wave_and_of_w3_are_in_the_sheet(self):
        self.assertIn('連鎖龍紋', hr.instruction(self.plan, 1, 1))
        self.assertIn('時崎狂三', hr.instruction(self.plan, 3, 1))
        self.assertIn('華霜婷', hr.instruction(self.plan, 3, 1))

    def test_the_gauge_floor_stops_a_cast_and_not_a_plain_move(self):
        cast_move = self.plan['waves'][5]['heart']['moves'][0]
        plain_move = self.plan['waves'][3]['heart']['moves'][0]
        hr.check_gauge(self.plan, 50, cast_move)
        hr.check_gauge(self.plan, 55, cast_move)
        with self.assertRaisesRegex(hr.Stop, 'below 50'):
            hr.check_gauge(self.plan, 45, cast_move)
        with self.assertRaisesRegex(hr.Stop, 'unreadable'):
            hr.check_gauge(self.plan, None, cast_move)
        hr.check_gauge(self.plan, 10, plain_move)   # no cast: the floor does not matter
        hr.check_gauge(self.plan, None, plain_move)

    def test_the_gods_plan_has_no_floor(self):
        gods = hr.load_plan('gods-rift-nightmare')
        hr.check_gauge(gods, None, gods['waves'][0]['heart']['moves'][0])

    def test_the_bank_after_a_move(self):
        self.assertEqual(hr.hearts_after((200, 200, 100), {1, 2, 6}), (0, 0, 0))
        self.assertEqual(hr.hearts_after((0, 0, 0), {1}, {0: 108, 1: 105, 5: 105}), (0, 105, 105))   # W2 m92: 四糸乃 A launched, B and 十香 banked
        self.assertEqual(hr.hearts_after((0, 100, 100), {1, 2, 6}, {0: 102, 1: 100, 5: 100}), (0, 0, 0))

    def test_the_launch_result_decides_the_stop(self):
        move = self.plan['waves'][5]['heart']['moves'][0]
        self.assertEqual(hr.check_launch({'launched': 3, 'planned': 3, 'still_charged': [], 'charged_now': []}, move), 'launched=3/3')
        with self.assertRaisesRegex(hr.Stop, r'launched=2/3 still_charged=\[2\]'):
            hr.check_launch({'launched': 2, 'planned': 3, 'still_charged': [2], 'charged_now': [2]}, move)   # 地獄級 m98
        self.assertIn('unreadable', hr.check_launch(None, move))

    def test_the_board_check_names_unread_cells_and_wrong_colours(self):
        move = self.plan['waves'][2]['heart']['moves'][0]   # 鏖殺公 on a non-Dark rune
        board = {(x, y): 'w' for x in range(6) for y in range(5)}
        self.assertTrue(hr.check_board(board, move)[0])
        board[(2, 3)] = None
        ok, why = hr.check_board(board, move)
        self.assertFalse(ok)
        self.assertEqual(why, 'HAND: cells not read with confidence: 2,3')
        board[(2, 3)] = 'd'   # Dark after a cast that must not leave Dark
        ok, why = hr.check_board(board, move)
        self.assertFalse(ok)
        self.assertIn('2,3=d', why)
        w6 = self.plan['waves'][5]['heart']['moves'][0]   # a plain LIGHT rune: 30 Light
        self.assertTrue(hr.check_board({(x, y): 'l' for x in range(6) for y in range(5)}, w6)[0])
        self.assertFalse(hr.check_board({(x, y): 'w' for x in range(6) for y in range(5)}, w6)[0])
        w1 = self.plan['waves'][0]['heart']['moves'][0]   # 士道 with taps 0,0,1,1,5: Water, Water, Hearts, Hearts, Hearts, Dark
        sd = {(x, y): ('w' if x < 2 else 'd' if x == 5 else 'h') for x in range(6) for y in range(5)}
        self.assertTrue(hr.check_board(sd, w1)[0])
        sd[(3, 1)] = 'w'
        self.assertFalse(hr.check_board(sd, w1)[0])

    def test_show_prints_every_move_and_the_stop_rules(self):
        out = io.StringIO()
        old = sys.stdout
        sys.stdout = out
        try:
            self.assertEqual(hr.main(['diva-hell', '--show']), 0)
        finally:
            sys.stdout = old
        text = out.getvalue()
        self.assertEqual(text.count('CAST 1:') >= 8, True)
        self.assertIn('ENGINE STOP RULES', text)
        self.assertIn('悸動 under 50 before a cast: stop.', text)

    def test_play_refuses_without_a_pinned_phone(self):
        old = os.environ.pop('TOS_SERIAL', None)
        try:
            with self.assertRaisesRegex(hr.Stop, 'TOS_SERIAL'):
                hr.play(self.plan, '.', 'prep.png')
        finally:
            if old is not None:
                os.environ['TOS_SERIAL'] = old

    def test_send_is_refused_even_with_a_pinned_phone(self):
        """Review 89 round 2 (M2): the send path never ran and does not exist any more."""
        os.environ['TOS_SERIAL'] = 'test-serial'
        try:
            with self.assertRaisesRegex(hr.Stop, '--send is refused'):
                hr.play(self.plan, '.', 'prep.png', send=True)
            self.assertFalse(hasattr(hr, 'send_move'))
            with self.assertRaises(SystemExit):
                with redirect_stderr(io.StringIO()):
                    hr.main(['diva-hell', '--play', '.', '--prep-frame', 'x.png', '--bogus'])
            self.assertEqual(hr.main(['diva-hell', '--play', '.', '--prep-frame', 'x.png', '--send']), 2)
        finally:
            del os.environ['TOS_SERIAL']

    def test_an_incomplete_profile_refuses_the_loop(self):
        """The profile 1-29 has text_complete false: the loop refuses like turn.py --team, unless the commander passes --team-incomplete-ok."""
        os.environ['TOS_SERIAL'] = 'test-serial'
        try:
            with self.assertRaisesRegex(hr.Stop, 'incomplete'):
                hr.play(self.plan, '.', 'prep.png')
        finally:
            del os.environ['TOS_SERIAL']

    def test_the_sheet_prints_the_notes_the_dangers_and_the_hp_floor(self):
        """Review 89 round 2 (M5, L9): W6 says that the kill costs gauge percent of max HP (50% in run 2), the move note and the stop lines are on the sheet."""
        text = hr.instruction(self.plan, 6, 1)
        self.assertIn('HP floor of the wave 100%', text)   # round 3: W6 is moved at full HP (the sheet and the heart block say the same)
        self.assertIn('50% of max HP', text)
        self.assertIn('DANGER: the kill cost is NOT always 0', text)
        self.assertIn('move note:', text)
        self.assertIn('m141 (1), m143 (2)', text)
        self.assertNotIn('SECOND tap', text)
        self.assertNotIn('sure', text.split('move note:')[1].split('STOP')[0].replace('no tap is proven to be sure', ''))
        self.assertNotIn('kill costs 0', text.replace('the kill cost is NOT always 0', ''))
        self.assertIn('STOP: No move below FULL HP', text)
        self.assertEqual(self.plan['waves'][5]['min_hp_percent'], 100)
        self.assertIn('Hearts-only first batch', hr.instruction(self.plan, 2, 2))

    def test_run_3_facts_are_in_the_plan_and_the_profile(self):
        """Commander note N2: what the logs show (misses of run 3, helper not official), the freeze icon without a number, and the open shield-decision gap of the two-phase planner."""
        import team_profile
        profile = team_profile.load(team_profile.path_of('1-29'))
        launch = profile['engine']['launch']
        self.assertIn('m138 (1), m139 (2), m141 (1), m143 (2)', launch['source'])
        self.assertIn('not the official one', launch['source'])
        self.assertIn('cause unknown', launch['source'])
        self.assertNotIn('first tap landed every time', launch['order'])
        self.assertNotIn('SECOND tap', launch['order'])
        ice = next(a for a in profile['engine']['proven_actives'] if a['name'] == '冰結傀儡')
        self.assertTrue(any('WITHOUT a number' in x for x in ice['fails_under']))
        sheet = hr.instruction(self.plan, 7, 3)
        self.assertIn('freeze icon without a number', sheet)
        self.assertTrue(any('OPEN TOOL GAP' in h and 'shield' in h for h in self.plan['engine']['hand']))

    def test_the_w6_expect_line_and_the_stop_rule_agree(self):
        move = self.plan['waves'][5]['heart']['moves'][0]
        self.assertIn('STOP, do not cast or move again', move['expect'])
        self.assertNotIn('cast 鏖殺公 on a plain Light rune again', move['expect'])


class TheLoopBody(unittest.TestCase):
    """Work order 115 (review 89 round 3, L5; issue 27): the body of `play` on a fake capture (no phone, no OCR model, no node): the prints of each move, the capture names, a second start in the
    same run folder, and the `--hearts` of the operator for the first move only. The fake `drag.py --capture-ref` creates its file EXCLUSIVELY, as the real one does."""

    def setUp(self):
        import tempfile
        import numpy
        import drag
        from unittest import mock
        self.plan = hr.load_plan('diva-hell')
        self.tmp = tempfile.TemporaryDirectory(prefix='hr115-')
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name) / 'run'
        self.captures = []
        os.environ['TOS_SERIAL'] = 'test-serial'
        self.addCleanup(os.environ.pop, 'TOS_SERIAL', None)

        def run_cmd(cmd, **kw):
            ref = Path(cmd[cmd.index('--capture-ref') + 1])
            self.captures.append(ref.name)
            if ref.exists():   # the real tool opens the file with exclusive create
                return sp.CompletedProcess(cmd, 1, stdout=b'file exists')
            ref.write_bytes(f'capture {len(self.captures)}'.encode())
            return sp.CompletedProcess(cmd, 0, stdout=b'')
        for target, value in (
                (hr, dict(run_cmd=run_cmd, read_gauge=lambda frame, reader: 60, board_letters=lambda frame: {}, check_board=lambda letters, move: (True, 'the board is the one the cast makes'))),
                (hr.team_profile, dict(check_frame=lambda profile, frame: {'ok': True})),
                (drag, dict(raw_frame=lambda data: numpy.zeros((1170, 540, 3), numpy.uint8)))):
            for name, fake in value.items():
                patcher = mock.patch.object(target, name, fake)
                patcher.start()
                self.addCleanup(patcher.stop)
        import screen
        patcher = mock.patch.object(screen, 'engine', lambda: None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def play(self, **kw):
        lines, prompts = [], []
        try:
            hr.play(self.plan, self.run_dir, 'prep.png', out=lines.append, ask=prompts.append, allow_incomplete=True, **kw)
        except hr.Stop as stop:
            return lines, prompts, str(stop)
        return lines, prompts, None

    def test_the_loop_prints_every_move_until_the_first_move_it_may_not_plan(self):
        lines, prompts, stop = self.play()
        text = '\n'.join(lines)
        self.assertIn('touch-route move needs --start/--end', stop, 'move 8 (W5) starts on GO: HAND. The touch-route moves before it have no start/end rule (issue #163)')
        self.assertEqual(text.count('GAUGE 60'), 8, 'the gauge is read before each of the 8 moves that start')
        self.assertEqual(text.count('SEND (by hand) drag.py RUN'), 7, 'seven moves are printed with a planner and a drag command')
        self.assertEqual(text.count('PLAN node phone/autospin.js'), 7)
        self.assertIn('--launch-slots 2,1,6', text)
        self.assertEqual(text.count('--touch-route'), 6, 'W2 moves 2 to 4, W3 and W4 in their commands, W5 in the stop')
        self.assertEqual(text.count('BOARD OK'), 7)
        self.assertEqual(len(prompts), 14, 'two prompts for each printed move; nothing is sent by the loop')
        self.assertEqual(sorted(p.name for p in self.run_dir.iterdir()), sorted(f'hr{n}.{k}.raw' for n in range(1, 8) for k in ('before', 'ref')) + ['hr8.before.raw'])

    def test_a_second_start_in_the_same_run_folder_works_and_overwrites_nothing(self):
        self.play()
        first = {p.name: p.read_bytes() for p in self.run_dir.iterdir()}
        lines, prompts, stop = self.play(start=5)
        self.assertIn('touch-route move needs', stop)
        self.assertNotIn('capture failed', stop)
        names = sorted(p.name for p in self.run_dir.iterdir())
        self.assertIn('hr5.before.2.raw', names)
        self.assertIn('hr6.ref.2.raw', names)
        for name, data in first.items():
            self.assertEqual((self.run_dir / name).read_bytes(), data, f'{name} was not touched')
        lines, prompts, stop = self.play(start=6)
        self.assertIn('hr6.before.3.raw', sorted(p.name for p in self.run_dir.iterdir()))

    def test_fresh_path_names_and_its_limit(self):
        d = Path(self.tmp.name)
        self.assertEqual(hr.fresh_path(d, 'hr3.ref.raw'), d / 'hr3.ref.raw')
        (d / 'hr3.ref.raw').write_bytes(b'x')
        self.assertEqual(hr.fresh_path(d, 'hr3.ref.raw'), d / 'hr3.ref.2.raw')
        (d / 'hr3.ref.2.raw').write_bytes(b'x')
        self.assertEqual(hr.fresh_path(d, 'hr3.ref.raw'), d / 'hr3.ref.3.raw')
        with self.assertRaisesRegex(hr.Stop, 'use a new RUN_DIR'):
            for k in range(2, 6):
                (d / f'hr3.ref.{k}.raw').write_bytes(b'x')
            hr.fresh_path(d, 'hr3.ref.raw', limit=3)

    def test_the_hearts_of_the_operator_are_for_the_first_move_only(self):
        lines, prompts, stop = self.play(hearts=(10, 20, 30))
        plans = [l for l in lines if l.startswith('PLAN ')]
        self.assertIn('--touch-hearts=0:10,1:20,5:30', plans[0], 'the first move uses what the operator sees')
        self.assertIn('--touch-hearts=0:200,1:200,5:100', plans[1], 'the second move uses the bank of the plan')
        self.assertTrue(all('0:10,1:20,5:30' not in l for l in plans[1:]))
        self.assertTrue(any(l.startswith('HEARTS the plan bank') and '10/20/30' in l for l in lines))
        lines, prompts, stop = self.play(start=2, hearts=(10, 20, 30))
        self.assertIn('--touch-hearts=0:10,1:20,5:30', [l for l in lines if l.startswith('PLAN ')][0], 'the first move that is played, not move 1')

    def test_the_text_says_what_the_loop_does_and_does_not_do(self):
        doc = hr.__doc__
        self.assertIn('What it does NOT do', doc)
        self.assertIn('no caller in this loop', doc)
        self.assertNotIn('print the\nlaunch result', doc)


@unittest.skipIf(B is None or not (B / 'm90.plan').is_file(), 'the recorded run (gods-night/b) is not on this machine')
class Replay(unittest.TestCase):
    """The dry mode: the plan must reproduce what was sent (planner kind, hearts, target, steps, barred colours, launch slots and order, tap flags, the floor)."""
    def test_diva_hell_reproduces_the_13_recorded_moves_of_run_4(self):
        """Review 94 H1: the plan is the main line, not the line of runs 1 to 3. The moves that used 100 steps match exactly; m150 to m155 were planned with 120 steps, m152 to m155 with the two-phase
        planner (issue #163: the plan has the line of runs 5 to 7 there); m157 was the second try of W4."""
        plan = hr.load_plan('diva-hell')
        self.assertEqual(hr.replay(plan, B, pairs(DIVA_100)), [])
        diffs = hr.replay(plan, B, pairs(DIVA))
        self.assertEqual([d for d in diffs if 'steps' in d], [f'm{n}: steps 120 recorded, 100 derived' for n in range(150, 156)])
        self.assertEqual([d for d in diffs if 'kind' in d], [f'm{n}: planner kind two-phase recorded, touch-route derived' for n in range(152, 156)])
        self.assertEqual([d for d in diffs if 'launch slots' in d], ['m153: launch slots [2, 6, 1] recorded, [2, 1, 6] derived', 'm155: launch slots [2, 6, 1] recorded, [6, 1, 2] derived'])
        self.assertEqual(len(diffs), 13)
        self.assertTrue(diffs[12].startswith("m157: touch columns 5:70 recorded, not in the plan's touch_cols ['0:34,1:34,5:22'"))

    def test_diva_hell_reproduces_waves_1_to_4_of_runs_5_to_7(self):
        plan = hr.load_plan('diva-hell')
        for moves in RUNS_5_TO_7:
            with self.subTest(moves=moves):
                self.assertEqual(hr.replay(plan, B, pairs(moves)), [])

    def test_gods_reproduces_its_plain_moves(self):
        diffs = hr.replay(hr.load_plan('gods-rift-nightmare'), B, pairs(GODS))
        self.assertEqual(diffs, [])

    def test_a_wrong_plan_is_reported_move_by_move(self):
        plan = hr.load_plan('diva-hell')
        plan['waves'][1]['heart']['moves'][0]['hearts'] = '0/0/100'
        plan['waves'][5]['heart']['moves'][0]['launch'] = [1, 2, 6]
        plan['waves'][3]['heart']['moves'][0]['solver'] = {'first-wave-no': 'd,l,w'}
        diffs = [d for d in hr.replay(plan, B, pairs(DIVA_100 + ',2.1=171,4.1=176'))]
        self.assertEqual(sorted(d.split(':')[0] for d in diffs), ['m160', 'm171', 'm176'])

    def test_the_cli_replay_exit_codes(self):
        base = ['diva-hell', '--replay', str(B), '--moves']
        self.assertEqual(hr.main([*base, DIVA_100]), 0)
        self.assertEqual(hr.main([*base, DIVA]), 1)   # the 120-step moves of the start of run 4 and the second try m157
        self.assertEqual(hr.main([*base, '1.1=151']), 1)   # the wrong recorded move: m91 starts from 200/200/100 too, but not with Dark barred only




def plan_board(board, flags):
    """Send a recorded board through the real planner (node phone/autospin.js --dry) with FLAGS. Returns (the TOUCH_RESULT line, a refusal text or '', {column: predicted hearts})."""
    done = sp.run(['node', str(ROOT / 'phone' / 'autospin.js'), '--board', str(board), '--dry', '--raw-board-log', *flags], capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=ROOT, timeout=120)
    text = done.stdout + done.stderr
    result = next((l for l in text.splitlines() if 'TOUCH_RESULT=' in l), '')
    bad = [l for l in text.splitlines() if any(w in l for w in ('ABORT', 'short of', 'ERROR'))]
    points = next((l for l in text.splitlines() if 'TOUCH_POINTS=' in l), '')
    found = {int(c): int(v) for c, v in re.findall(r'(\d):(\d+)', points.split('TOUCH_POINTS=')[1].split(' ')[0])} if points else {}
    return result, ' | '.join(bad), found


@unittest.skipIf(B is None or not (B / 'm157.board').is_file() or sp.run(['node', '--version'], capture_output=True).returncode != 0, 'the recorded boards (gods-night/b) or node are not here')
class FarmColumns(unittest.TestCase):
    """Review 94 round 2 H and round 3 H: the flags that the plan derives must give, on the recorded boards of runs 4 to 7, a plan that is `ok` AND lets every launch slot reach 100 hearts
    (the planner says ok for a plan that charges nobody). The planner is the real one."""
    GROUPS = {(4, 1): (176, 196, 216), (5, 1): (158, 177, 197, 217), (5, 2): (159, 178, 198, 218), (6, 1): (160, 179, 199, 219), (6, 2): (161, 220), (7, 1): (162, 180, 200, 221), (7, 2): (163, 181, 201, 222)}   # all 26 touch-route boards of runs 4 to 7 (round 4: 19 before)

    def test_the_first_candidate_is_ok_and_charges_every_launch_slot_on_the_boards_of_runs_4_to_7(self):
        plan = hr.load_plan('diva-hell')
        for (wave_no, index), boards in self.GROUPS.items():
            wave = plan['waves'][wave_no - 1]
            move = wave['heart']['moves'][index - 1]
            bank = dict(zip((0, 1, 5), hr.parse_hearts(move['hearts'])))
            for n in boards:
                result, bad, points = plan_board(B / f'm{n}.board', hr.planner_flags(plan, wave, move))
                with self.subTest(wave=wave_no, move=index, board=n):
                    self.assertEqual(bad, '', result)
                    self.assertTrue(result.endswith('ok'), result)
                    for slot in move['launch']:
                        col = slot - 1
                        if col in bank:
                            self.assertGreaterEqual(max(bank[col], points.get(col, 0)), move['target'], f'slot {slot} cannot launch: {points}')

    def test_w4_charges_slots_1_and_2_not_only_column_5(self):
        """Round 3 High: the candidates of W4 were `5:70` (a copy of m157, the second try): the planner said ok and slots 1 and 2 stayed at 0 to 24. Runs 5 to 7 sent 0:34,1:34,5:22."""
        plan = hr.load_plan('diva-hell')
        move = plan['waves'][3]['heart']['moves'][0]
        self.assertTrue(all(c.startswith('0:34,1:34,5:') for c in move['touch_cols']), move['touch_cols'])
        wave = plan['waves'][3]
        result, bad, points = plan_board(B / 'm176.board', ['--touch-route', '--touch-steps=100', '--touch-have=0:0,1:0,5:0', '--touch-cols=5:70', '--first-wave-no=d,l', '--first-combos=2+'])
        self.assertEqual(bad, '', result)                    # the old candidate: the planner says ok ...
        self.assertLess(points.get(0, 0), 100)               # ... and slot 1 stays under 100
        self.assertLess(points.get(1, 0), 100)
        result, bad, points = plan_board(B / 'm176.board', hr.planner_flags(plan, wave, move))
        self.assertGreaterEqual(points[0], 100)
        self.assertGreaterEqual(points[1], 100)

    def test_without_the_columns_the_same_boards_end_short_or_abort(self):
        """The flags of round 2 (no --touch-cols): W6 asks 34 steps for each of the three columns = 102 of 100: short."""
        plan = hr.load_plan('diva-hell')
        wave = plan['waves'][5]
        move = wave['heart']['moves'][0]
        flags = [f for f in hr.planner_flags(plan, wave, move) if not f.startswith('--touch-cols')]
        result, bad, _ = plan_board(B / 'm160.board', flags)
        self.assertNotEqual(bad, '', result)

    def test_a_replay_that_reads_the_columns_names_a_wrong_candidate(self):
        plan = hr.load_plan('diva-hell')
        plan['waves'][5]['heart']['moves'][0]['touch_cols'] = ['0:34,1:34,5:30']
        diffs = hr.replay(plan, B, [(6, 1, 160)])
        self.assertEqual(len(diffs), 1)
        self.assertIn("m160: touch columns 0:34,1:34,5:18 recorded, not in the plan's touch_cols", diffs[0])

    def test_runs_5_to_7_reproduce_the_columns_of_w4_and_the_boss(self):
        plan = hr.load_plan('diva-hell')
        diffs = hr.replay(plan, B, [(4, 1, 176), (4, 1, 216)])
        self.assertEqual([d for d in diffs if 'touch columns' in d], [])


@unittest.skipIf(B is None or not (B / 'm91.ref.png').is_file(), 'the recorded frames (gods-night/b) are not on this machine')
class Gauge(unittest.TestCase):
    """The 悸動 number under the enemy on the frames of the real run: 50 at the start, 55 after the Heart first batch of m91 (the run table of DIVA-HELL-REPORT.md)."""
    @classmethod
    def setUpClass(cls):
        import screen
        cls.reader = screen.engine()

    def test_the_numbers_of_the_run(self):
        expected = {90: 50, 91: 50, 92: 55, 93: 55, 95: 55, 99: 55, 100: 55, 103: 55}
        for n, value in expected.items():
            with self.subTest(move=n):
                self.assertEqual(hr.read_gauge(cv2.imread(str(B / f'm{n}.ref.png')), self.reader), value)

    def test_a_frame_without_the_ring_gives_no_number(self):
        """The gods frames have a turn counter (RD 29) where the box is: never a gauge (readings that are no multiple of 5 are dropped)."""
        for n in (33, 45):
            with self.subTest(move=n):
                self.assertIsNone(hr.read_gauge(cv2.imread(str(B / f'm{n}.ref.png')), self.reader))


if __name__ == '__main__':
    unittest.main()
