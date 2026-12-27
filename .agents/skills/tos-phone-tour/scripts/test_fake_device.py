"""Work order 65: the fake phone and the pure parts of the replay rig. Synthetic frames, no recorded data, no solver, no OCR, no
adb, no touch. (The slow test test_replay_session.py replays real recorded sessions.)"""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import drag
import fake_device as fd
import replay_session as rs
import touch_profile

SERIAL = 'FAKE0001'
PATH = [(0, 0), (1, 0), (1, 1), (2, 1)]


def frame(value):
    return bytes([value]) * fd.RAW_BYTES


def device(**kw):
    scene = fd.Scene('t1', pre=[frame(1)], gate=frame(2), post=frame(3), after=frame(4), **kw)
    return fd.FakeDevice([scene, fd.Scene('t2', pre=[frame(5)])], serial=SERIAL)


def adb(*args):
    return subprocess.check_output(['adb', '-s', SERIAL, *args])


class Clock(unittest.TestCase):
    def test_sleep_moves_the_clock_and_names_never_repeat(self):
        clock = fd.FakeClock(start=10.0)
        clock.sleep(2.5)
        clock.sleep(-1)
        self.assertEqual(clock.monotonic(), 12.5)
        self.assertNotEqual(clock.time_ns(), clock.time_ns())


class Seam(unittest.TestCase):
    def test_queries_and_frames_come_from_the_recording(self):
        dev = device()
        with dev.installed():
            self.assertIn(b'Awake', adb('shell', 'dumpsys power'))
            self.assertIn(b'com.madhead.tos.zh/', adb('shell', 'dumpsys window | grep mCurrentFocus'))
            self.assertIn(b'cur=1080x2340', adb('shell', 'dumpsys window displays'))
            self.assertIn(b'level: 80', adb('shell', 'dumpsys battery'))
            drag.capture_ready(['adb', '-s', SERIAL])   # the real guard runs against the fake answers
            self.assertEqual(drag.capture_raw(['adb', '-s', SERIAL])[:2], bytes([1, 1]))

    def test_frames_follow_the_drag_and_the_next_scene_after_it(self):
        dev = device()
        cmd = ['adb', '-s', SERIAL]
        with dev.installed():
            self.assertEqual(drag.capture_raw(cmd)[:1], bytes([1]))             # planning capture
            dev.begin_drag()
            self.assertEqual(drag.capture_raw(cmd)[:1], bytes([2]))             # gate capture, before touch-down
            with dev.stream(cmd, None) as stream:
                stream.write(b'd 0 90 1330 100\nc\n')
                stream.write(b'm 0 120 1330 100\nc\n')
                stream.write(b'u 0\nc\n')
            self.assertEqual(drag.capture_raw(cmd)[:1], bytes([3]))             # after the release: the recorded last sample
            dev.end_drag()
            self.assertEqual(drag.capture_raw(cmd)[:1], bytes([5]))             # next scene
        self.assertEqual([e[1] for e in dev.drags[0].events], ['d', 'm', 'u'])

    def test_the_stream_records_the_cells_of_a_real_schedule(self):
        dev = device()
        profile = touch_profile.FAST_HOLD
        with dev.installed():
            dev.begin_drag()
            with dev.stream(['adb', '-s', SERIAL], None) as stream:
                for kind, x, y in ((k, x, y) for _, k, x, y in touch_profile.timeline(list(touch_profile.points(PATH, profile)), profile)):
                    stream.write(touch_profile.packet(kind, x, y))
            dev.end_drag()
        self.assertEqual(dev.drags[0].cells(), PATH)

    def test_a_missing_frame_stops_the_run_and_no_tool_swallows_it(self):
        dev = fd.FakeDevice([fd.Scene('t1', pre=[frame(1)], repeat_pre=False)], serial=SERIAL)
        cmd = ['adb', '-s', SERIAL]
        with dev.installed():
            drag.capture_raw(cmd)
            with self.assertRaises(fd.RecordingEnded) as stop:
                try:
                    drag.capture_raw(cmd)
                except Exception:   # what the tools do with errors: must not catch it
                    self.fail('RecordingEnded was caught as an Exception')
            self.assertIn('RECORDING ENDS', str(stop.exception))
            dev.begin_drag()
            with self.assertRaisesRegex(fd.RecordingEnded, 'gate'):
                drag.capture_raw(cmd)

    def test_the_post_frame_of_an_unsettled_drag_is_served_once_then_the_window_ends(self):
        dev = device(post_mode='ends')
        cmd = ['adb', '-s', SERIAL]
        with dev.installed():
            dev.begin_drag()
            drag.capture_raw(cmd)
            with dev.stream(cmd, None) as stream:
                stream.write(b'd 0 90 1330 100\nc\nu 0\nc\n')
            before = dev.clock.now
            drag.capture_raw(cmd)
            self.assertLess(dev.clock.now - before, 5)
            drag.capture_raw(cmd)
            self.assertGreater(dev.clock.now - before, 1000)   # the live window ended without a stable board
            dev.end_drag()

    def test_no_real_adb_and_a_pinned_serial(self):
        dev = device()
        with dev.installed():
            with self.assertRaises(fd.RecordingEnded):
                subprocess.Popen(['adb', 'devices'])
            with self.assertRaisesRegex(fd.RecordingEnded, 'pinned'):
                subprocess.check_output(['adb', '-s', 'other', 'shell', 'dumpsys power'])
            with self.assertRaisesRegex(fd.RecordingEnded, 'no answer'):
                adb('shell', 'input tap 1 1')
            self.assertEqual(subprocess.check_output(['python', '-c', 'print(7)']).strip(), b'7')   # other commands run for real

    def test_frames_from_png_use_the_status_reduction(self):
        import cv2
        import numpy as np
        with tempfile.TemporaryDirectory() as folder:
            png = Path(folder) / 'a.png'
            cv2.imwrite(str(png), np.full((2340, 1080, 3), (10, 20, 30), np.uint8))
            data = fd.raw_bytes(png)
        self.assertEqual((len(data), data[:3]), (fd.RAW_BYTES, bytes([30, 20, 10])))   # BGR file, RGB bytes


LOG = '''2026-12-09T19:00:00+08:00 | 1-before.png | tap 540,2172 | battle-bar
2026-12-09T19:15:45+08:00 | t1 | guarded spin --first-combos 5+ --dry | t1.log
2026-12-09T19:15:48+08:00 | t1 | guarded spin exit 0 | do not retry automatically
2026-12-09T19:16:03+08:00 | t2 | guarded spin --first-combos=5+ | t2.log
2026-12-09T19:16:06.1+08:00 | t2 | cell 1,0 Heart: not pixel-identical, accepted by rule a (tolerant match)
2026-12-09T19:16:06.2+08:00 | drag-gate-17968.raw | t2.ref.raw | t2.log | animated=none | guard one drag from (0, 0), 26 moves
2026-12-09T19:16:23.0+08:00 | drag-gate-17968.raw | capture_age_s=0.485 | down_attempted=True | profile=fast-hold | schedule=host | stream_exit=137 | observer=raw | samples=13 changed=True stable_s=1.016 | down_to_up_ms=5328.0
2026-12-09T19:16:23.1+08:00 | drag-gate-17968.raw | exit=0 | Changed board remained stable; screen check passed.
2026-12-09T19:16:23+08:00 | t2 | guarded spin exit 0 | do not retry automatically
2026-12-09T19:16:30+08:00 | t2 | STATUS wave=? hp=1/2 (50%) enemy_cd=? board=ordinary screen=battle changed=yes combos_seen=?
2026-12-09T19:17:00+08:00 | t3 | guarded spin --first-combos=5+ | t3.log
2026-12-09T19:17:05+08:00 | t3 | guarded spin exit 1 | do not retry automatically
2026-12-09T19:17:30.1+08:00 | drag-gate-17969.raw | t3.ref.raw | t3.log | animated=none | guard one drag from (0, 0), 20 moves
2026-12-09T19:17:40.1+08:00 | drag-gate-17969.raw | exit=3 | Touch-down attempted; drag outcome uncertain.
2026-12-09T19:18:14.1+08:00 | drag-gate-17970.raw | b1w3-ref.png | b1w3.plan | animated=none | guard one drag from (1, 2), 20 moves
2026-12-09T19:18:21.7+08:00 | drag-gate-17970.raw | exit=0 | Changed board remained stable; screen check passed.
2026-12-09T19:20:00.1+08:00 | drag-gate-17971.raw | w7ref.png | w7plan.log | animated=none | guard one drag from (5, 0), 19 moves
2026-12-09T19:20:00.2+08:00 | exception move | relic W4: the commander checked the frame | skipped [(2, 0, 'Water^')]
2026-12-09T19:20:09.1+08:00 | drag-gate-17971.raw | exit=0 | Changed board remained stable; screen check passed.
2026-12-09T19:21:00.1+08:00 | drag-gate-17972.raw | w7ref.png | w7plan.log | animated=none | guard one drag from (5, 0), 19 moves
2026-12-09T19:21:01.1+08:00 | drag-gate-17972.raw | exit=1 | Refused before touch.
'''


class Parsing(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        (Path(self.dir.name) / 'actions.log').write_text(LOG, encoding='utf-8')
        self.turns = {t.name: t for t in rs.parse_actions(Path(self.dir.name))}

    def test_turns_options_and_live_outcomes(self):
        t1, t2, t3, w3 = (self.turns[n] for n in ('t1', 't2', 't3', 'b1w3'))
        self.assertEqual((t1.options, t1.dry, rs.live_state(t1)), (['--first-combos=5+', '--dry'], True, 'dry-ok'))   # `--x 5+` is joined as spin.sh does
        self.assertEqual((rs.live_state(t2), t2.gate['profile'], t2.gate['schedule'], t2.gate['samples']), ('played', 'fast-hold', 'host', '13'))
        self.assertEqual(t2.status[:12], 'STATUS wave=')
        self.assertEqual(len(t2.live_notes), 1)
        self.assertEqual(rs.live_state(t3), 'refused')                              # the spin was refused ...
        self.assertEqual((t3.manual or {}).get('exit'), 3)                          # ... and the commander sent it by hand (uncertain)
        self.assertEqual((w3.kind, rs.live_state(w3), w3.ref, w3.plan), ('drag', 'played', 'b1w3-ref.png', 'b1w3.plan'))

    def test_order_is_the_recorded_order(self):
        self.assertEqual([t.name for t in rs.parse_actions(Path(self.dir.name))], ['t1', 't2', 't3', 'b1w3', 'w7plan', 'w7plan#2'])

    def test_an_exception_move_is_not_a_move_that_the_guard_accepted(self):
        exception, refused = self.turns['w7plan'], self.turns['w7plan#2']
        self.assertEqual(rs.live_state(exception), 'exception')      # played live only because the commander's script skipped cells of the guard
        self.assertEqual(rs.live_state(refused), 'refused')
        self.assertEqual(rs.live_state(self.turns['b1w3']), 'played')


PLAN_OK = '''[TOS] BOARD_ROW0=Heart,Water,Wood,Wood,Fire,Fire
[TOS] SOLVE ms=2678 engine=HaveSearch start=1,0 moves=3 first=5 firstAttr=5 firstRunes=15 combos=7 chains=2 weight=38
[TOS] PATH=1,0 1,1 1,2 2,2
[TOS] FIRST_WAVE_HAVE_RESULT=Water:3,Fire:3 ok
[TOS] FIRST_WAVE_CLEARED=1,0 2,0
[TOS] DRY_RUN=1 (no touch sent)
'''


class Constraints(unittest.TestCase):
    def check(self, options, text=PLAN_OK):
        return rs.constraints(options, rs.plan_facts(text))

    def test_a_plan_that_keeps_its_options_breaks_nothing(self):
        self.assertEqual(self.check(['--first-combos=5+', '--first-wave-have=w,f', '--start=1,0', '--end=2,2', '--stop-rows=4']), [])

    def test_combo_floor_exact_count_and_cells_not_to_touch(self):
        self.assertTrue(self.check(['--first-combos=6+']))
        self.assertTrue(self.check(['--first-combos=6']))
        self.assertEqual(self.check(['--first-combos=5']), [])
        self.assertTrue(self.check(['--stop-cell=1,1']))                   # passes through 1,1
        self.assertEqual(self.check(['--stop-cell=2,2']), [])             # may END on it
        self.assertTrue(self.check(['--stop-cell=1,0']))                   # may not start on it
        self.assertTrue(self.check(['--start=0,0']))
        self.assertTrue(self.check(['--end=1,2']))

    def test_a_missing_or_failed_result_line_is_a_broken_shield(self):
        self.assertTrue(self.check(['--first-wave-no=d']))                 # no FIRST_WAVE_NO_RESULT line at all
        self.assertTrue(self.check(['--first-wave-have=w,f'], PLAN_OK.replace(' ok', ' FAIL')))
        self.assertEqual(rs.constraints([], rs.plan_facts('')), ['no plan'])


class Status(unittest.TestCase):
    def test_only_a_recorded_value_that_changed_is_a_difference(self):
        old = 'STATUS wave=? hp=212919/212919 (100%) enemy_hp=? enemy_cd=1,1 board=ordinary screen=battle changed=no combos_seen=? combos_planned=8'
        self.assertEqual(rs.status_diff(old, old), [])
        self.assertEqual(rs.status_diff(old, old.replace('enemy_hp=?', 'enemy_hp=100%').replace('wave=?', 'wave=new')), [])   # a field that the old line could not read
        self.assertEqual(rs.status_diff(old, old.replace('changed=no', 'changed=yes')), ['changed: no -> yes'])
        self.assertEqual(rs.status_diff(old, old.replace('board=ordinary', 'board=special:2,3')), ['board: ordinary -> special:2,3'])

    def test_summary_table_counts_each_verdict(self):
        rows = [rs.Row('s', 'a', 'spin', 'played', 'played', rs.SAME), rs.Row('s', 'b', 'spin', 'refused', 'played', rs.BETTER),
                rs.Row('s', 'c', 'spin', 'played', 'refused', rs.WORSE), rs.Row('s', 'd', 'spin', 'played', '-', rs.CANNOT)]
        self.assertEqual(rs.summary(rows), {'same': 1, 'better': 1, 'WORSE': 1, 'cannot-replay': 1})
        self.assertIn('WORSE', rs.table({'s': rows}))


BOARD = ['Fire,Water,Fire,Fire,Wood,Wood', 'Wood,Light,Dark,Heart,Light,Dark', 'Heart,Dark,Light,Wood,Dark,Light',
         'Light,Heart,Wood,Dark,Heart,Wood', 'Dark,Wood,Heart,Light,Wood,Heart']


def plan_text(first, path='0,0 1,0', extra=''):
    rows = ''.join(f'[TOS] BOARD_ROW{i}={row}\n' for i, row in enumerate(BOARD))
    return (rows + f'[TOS] SOLVE ms=5 engine=X start=0,0 moves=1 first={first} firstAttr=1 firstRunes=3 combos={first} chains=0 weight=1\n'
            f'[TOS] PATH={path}\n' + extra + '[TOS] DRY_RUN=1 (no touch sent)\n')


class Review65(unittest.TestCase):
    """Regression tests of review 65 (round 1)."""

    # H1: no wall-clock cap in the solver
    def test_the_solver_runs_without_its_time_cap(self):
        import turn_replay
        # no wall-clock cap, a fixed WORK budget instead (about the live cap of 8 s); the full run has the default budget of the tool
        self.assertEqual(rs.solver_options(['--first-combos=5+']), ['--first-combos=5+', '--search-ms=0', f'--search-states={rs.WORK_STATES}'])
        self.assertEqual(rs.solver_options(['--first-combos=5+'], None), ['--first-combos=5+', '--search-ms=0'])
        self.assertEqual(rs.solver_options(['--search-ms=500', '--search-states=9']), ['--search-ms=500', '--search-states=9'])   # recorded values are kept
        wrapped = turn_replay.no_time_cap(lambda *a, **k: ['--beam=800'])
        self.assertEqual(wrapped(1, 2, 3), ['--beam=800', '--search-ms=0', f'--search-states={rs.WORK_STATES}'])
        ladder = rs.plan_facts('[TOS] LADDER_WORK states=1001974 of 1000000 ms=5094 stopped_by=states result=not-found' + chr(10))['ladder']
        self.assertEqual(ladder, dict(states=1001974, budget=1000000, ms=5094, stopped_by='states'))
        self.assertIsNone(rs.plan_facts(plan_text(1))['ladder'])
        self.assertTrue(rs.plan_facts('[TOS] LADDER_WORK states=1 of 2 ms=8000 stopped_by=time result=not-found\n')['stopped_by_time'])
        self.assertFalse(rs.plan_facts('[TOS] LADDER_WORK states=1 of 2 ms=80 result=found\n')['stopped_by_time'])

    # M2: independent re-simulation, clear-all, max, drag plans
    def test_re_simulation_counts_the_first_batch_without_the_solver(self):
        facts = rs.plan_facts(plan_text(1))
        self.assertEqual(rs.simulate_first_batch(facts), (1, {(1, 0), (2, 0), (3, 0)}))
        self.assertEqual(rs.constraints(['--first-combos=1'], facts), [])
        lie = rs.plan_facts(plan_text(2))   # the solver says 2 first-batch combos, the board gives 1
        self.assertTrue(any('re-simulation counts 1' in b for b in rs.constraints(['--first-combos=1+'], lie)))
        self.assertTrue(any('re-simulation counts 1' in b for b in rs.self_check(lie)))
        wrong = rs.plan_facts(plan_text(1, extra='[TOS] FIRST_WAVE_CLEARED=0,1 1,1 2,1\n'))
        self.assertTrue(any('FIRST_WAVE_CLEARED' in b for b in rs.self_check(wrong)))
        marked = rs.plan_facts(plan_text(1).replace('Fire,Water,Fire', 'Fire,Water^,Fire'))
        self.assertIsNone(rs.simulate_first_batch(marked))   # a marked board is not simulated

    def test_clear_all_and_first_combos_max_are_checked(self):
        ok = rs.plan_facts(plan_text(1, extra='[TOS] CLEAR_ALL=Fire:3/3 ok\n'))
        miss = rs.plan_facts(plan_text(1, extra='[TOS] CLEAR_ALL=Fire:3/7 MISS\n'))
        self.assertEqual(rs.constraints(['--clear-all=f'], ok), [])
        self.assertTrue(any('CLEAR_ALL' in b for b in rs.constraints(['--clear-all=f'], miss)))
        self.assertTrue(any('CLEAR_ALL' in b for b in rs.self_check(miss)))              # also for a plan without options (drag row)
        self.assertTrue(rs.constraints(['--clear-all=f'], rs.plan_facts(plan_text(1))))   # no CLEAR_ALL line at all
        live = rs.plan_facts(plan_text(1).replace('first=1', 'first=4'))
        self.assertTrue(any('first-combos=max' in b for b in rs.constraints(['--first-combos=max'], rs.plan_facts(plan_text(1)), live)))
        self.assertEqual(rs.constraints(['--first-combos=max'], rs.plan_facts(plan_text(1)), rs.plan_facts(plan_text(1))), [])
        shield = rs.plan_facts(plan_text(1, extra='[TOS] AVOID_CLEAR_RESULT=Wood:0 locked_cleared=0 ok\n'))
        self.assertEqual(rs.constraints(['--avoid-clear=g'], shield), [])
        self.assertTrue(rs.constraints(['--avoid-clear=g'], rs.plan_facts(plan_text(1))))

    # M3: the live refusal reason and the better breakdown
    def test_the_live_refusal_is_named_with_its_class(self):
        spin = rs.Turn(name='y4')
        self.assertEqual(rs.live_refusal(spin, '[TOS] ABORT=first-combos first=4 required=>=7 (no touch sent)\n'),
                         ('solver', 'ABORT=first-combos first=4 required=>=7 (no touch sent)'))
        self.assertEqual(rs.live_refusal(spin, plan_text(1))[0], 'cell gate or route check')   # the solver finished, so a check after it refused
        self.assertEqual(rs.live_refusal(spin, None)[0], 'unknown')
        drag_turn = rs.Turn(name='w2plan', kind='drag', gate=dict(message='Refused before touch. GuardRefusal: Unknown or special rune'))
        self.assertEqual(rs.live_refusal(drag_turn, None), ('guard', 'Refused before touch. GuardRefusal: Unknown or special rune'))

    def test_better_rows_show_their_rules_and_are_counted_by_what_happened(self):
        rows = [rs.Row('s', 'a', 'spin', 'refused', 'accepted', rs.BETTER, rules='a+b'), rs.Row('s', 'b', 'spin', 'refused', 'played', rs.BETTER),
                rs.Row('s', 'c', 'spin', 'dry-fail', 'dry-ok', rs.BETTER), rs.Row('s', 'd', 'spin', 'played', 'played', rs.SAME, rules='a')]
        self.assertIn('better[a+b]', rows[0].line())
        self.assertNotIn('[', rows[3].shown_verdict())
        self.assertEqual(rs.better_breakdown(rows), {'accepted (stand-in gate frame)': 1, 'played': 1, 'dry run': 1})
        self.assertIn('better: 1 accepted (stand-in gate frame), 1 played, 1 dry run', rs.table({'s': rows}))

    # round 2 H1: more work than the live cap
    def test_a_plan_that_needs_more_work_is_its_own_verdict_and_not_better(self):
        rows = [rs.Row('s', 'x7', 'spin', 'dry-fail', 'dry-ok', rs.LATER), rs.Row('s', 'q7', 'spin', 'dry-fail', 'dry-ok', rs.BETTER)]
        table = rs.table({'s': rows})
        self.assertIn('more-work', table)
        self.assertEqual(rs.better_breakdown(rows), {'dry run': 1})   # the with-more-work row is not counted as better
        self.assertEqual(rs.summary(rows), {'more-work': 1, 'better': 1})

    # round 3 M2, L2, L4, L3
    def test_the_worker_count_is_read_and_shown_in_the_table(self):
        self.assertEqual(rs.plan_facts('[TOS] WORKERS=15 (beam sharded)' + chr(10))['workers'], 15)
        row = rs.Row('s', 'a', 'spin', 'dry-fail', 'dry-ok', rs.BETTER)
        row.workers = 15
        self.assertIn('solver workers: 15', rs.table({'s': [row]}))
        self.assertNotIn('solver workers', rs.table({'s': [rs.Row('s', 'a', 'spin', 'played', 'played', rs.SAME)]}))

    def test_a_failed_full_run_is_said(self):
        text = rs.full_failed_note(dict(states=1002394, budget=4000000, ms=9000, stopped_by='states'))
        self.assertIn('also found no plan', text)
        self.assertIn('4000000', text)

    def test_a_stand_in_frame_cannot_show_an_animated_live_cause(self):
        class Dev:
            extra = ['gate frame = reference frame (no drag was recorded)']
        self.assertTrue(rs.stand_in_note(Dev(), 'The saved user answers are invalid (Source frame changed.)'))
        self.assertTrue(rs.stand_in_note(Dev(), 'Unknown or special rune without a user answer: 1,4:Water^'))
        self.assertEqual(rs.stand_in_note(Dev(), 'ABORT=first-combos first=4'), [])
        Dev.extra = []                                                      # a real gate frame was recorded: nothing to say
        self.assertEqual(rs.stand_in_note(Dev(), 'Source frame changed'), [])

    def test_a_refused_plan_that_ran_out_the_work_budget_is_not_a_proof(self):
        import tempfile
        import turn_replay as tr
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            loop = work / 'turn-loop-x'
            loop.mkdir()
            (loop / 'turn-001.log').write_text('[TOS] LADDER_WORK states=1001000 of 1000000 ms=3000 stopped_by=states result=not-found' + chr(10), encoding='utf-8')
            self.assertTrue(tr.work_budget_used(work))
            (loop / 'turn-001.log').write_text('[TOS] LADDER_WORK states=900 of 1000000 ms=30 result=not-found' + chr(10), encoding='utf-8')
            self.assertFalse(tr.work_budget_used(work))                       # the search ended by itself: that is a real refusal

    # round 2 L2: the answer store
    def test_a_live_refusal_about_the_answer_store_is_flagged(self):
        self.assertTrue(rs.answer_store_refusal('Refused before touch. GuardRefusal: The saved user answers are invalid (Source frame changed.).'))
        self.assertTrue(rs.answer_store_refusal('Unknown or special rune without a user answer: 1,4:Water^'))
        self.assertFalse(rs.answer_store_refusal('ABORT=first-combos first=4 required=>=7'))

    # M1: transport
    def test_the_wifi_transport_uses_a_wifi_serial_and_its_own_profile(self):
        import route_limit
        usb, wifi = rs.make_context('s', 'w'), rs.make_context('s', 'w', 'wifi')
        self.assertFalse(touch_profile.is_wifi(usb['serial']))
        self.assertTrue(touch_profile.is_wifi(wifi['serial']))
        with fd.environment(wifi['serial']):
            self.assertEqual(touch_profile.choose(wifi['serial']).name, 'wifi-hold')
            self.assertEqual(drag.schedule_mode(['adb', '-s', wifi['serial']]), 'device')
            wifi_limit = route_limit.max_moves(None, touch_profile.choose(wifi['serial']), 15.0)
        with fd.environment(usb['serial']):
            self.assertEqual(drag.schedule_mode(['adb', '-s', usb['serial']]), 'host')
        self.assertLess(wifi_limit, route_limit.max_moves(None, touch_profile.FAST_HOLD))

    def test_a_route_longer_than_the_limit_is_called_by_design_not_hidden(self):
        note = rs.route_limit_note(rs.make_context('s', 'w'), 'conservative', 27)
        self.assertTrue(note and 'by design' in note[0] and '23' in note[0])
        self.assertEqual(rs.route_limit_note(rs.make_context('s', 'w'), 'conservative', 20), [])
        wifi = rs.route_limit_note(rs.make_context('s', 'w', 'wifi'), None, 40)   # 40 cells: inside 48 (host) but above the device-schedule limit
        self.assertTrue(wifi and 'device schedule' in wifi[0], wifi)


class TurnMode(unittest.TestCase):
    """Review 65 H2 and L1: what turn mode calls expected, and the text of a stop."""

    def test_only_a_handoff_a_finished_stage_and_the_turn_limit_are_expected(self):
        import turn_replay as tr
        verdict = lambda reason, **k: tr.classify_stop(reason, k.get('sent', 0), k.get('remaining', 3), k.get('own', {}), k.get('wave', {}))[0]
        for reason in ('plan_handoff:arena:W3:agent: puzzle', 'stage_finished', 'battle_ended', 'max_turns'):
            self.assertEqual(verdict(reason), rs.SAME)
        # work order 68: an uncertain drag is the right stop where the live move ended exit 3 as well; after a live exit 0 it is a stop to read
        uncertain = 'drag_uncertain_do_not_resend: No stable changed board within the observation window.'
        self.assertEqual(tr.classify_stop(uncertain, 1, 3, {}, {}, 3)[0], rs.SAME)
        self.assertEqual(tr.classify_stop(uncertain, 1, 3, {}, {}, 0)[0], rs.STOP)
        self.assertEqual(tr.classify_stop(uncertain, 1, 3, {}, {})[0], rs.STOP)
        self.assertEqual(tr.classify_stop(uncertain, 0, 3, {}, {}, 3)[0], rs.STOP)
        # a refusal or a stop after the move at a live-played scene is a stop to read, not `same`
        self.assertEqual(verdict('post_release:unknown_or_special_cell:2,1', sent=1), rs.STOP)
        self.assertEqual(verdict('unknown_or_special_cell:5,0'), rs.STOP)
        self.assertEqual(verdict('post_release:hp_hud_changed', sent=1), rs.STOP)
        self.assertEqual(verdict('solver_refused:[TOS] ABORT', own={'first-combos': '5+'}, wave={'first-combos': '5+'}), rs.STOP)
        # the same refusal where the live move used other options than the one set of its wave: the replay cannot say
        self.assertEqual(verdict('solver_refused:[TOS] ABORT', own={'first-combos': '6+'}, wave={'first-combos': '5+'}), rs.CANNOT)

    def test_only_is_refused_in_turn_mode_and_the_table_counts_uncertain_drags(self):
        """Review 68 L6 and L7."""
        with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
            rs.main(['arena-1209', '--tool', 'turn', '--only', 't2'])
        self.assertEqual(raised.exception.code, 2)
        quiet = rs.Row('s', 'a', 'turn', 'played', 'sent 1', rs.SAME, ['the live move ended exit 3 too (window expired, uncertain): the same stop is right'])
        plain = rs.Row('s', 'b', 'turn', 'played', 'sent 1', rs.SAME, ['expected stop'])
        text = rs.table({'s': [quiet, plain]})
        self.assertIn('same only because the live move ended exit 3 too: 1', text)
        self.assertNotIn('ended exit 3 too', rs.table({'s': [plain]}))

    def test_a_defender_skill_stop_is_listed_apart_and_is_never_a_stop_to_read(self):
        """Work order 72: turn.py reads the skill icon and stops before any touch (puzzle, start/end, time cut, unknown). The table lists those stops
        under their own line; they are neither expected stops of the plan nor `stop?`."""
        import turn_replay as tr
        verdict, note = tr.classify_stop('plan_handoff:defender_skill:time_cut', 0, 3, {}, {})
        self.assertEqual(verdict, rs.SAME)
        self.assertIn('defender_skill stop', note)
        row = rs.Row('arena-1209', 'battle1:W1', 'turn', 'played', 'sent 0', rs.SAME, [note])
        text = rs.table({'arena-1209': [row]})
        self.assertIn('defender_skill stops', text)
        self.assertIn('arena-1209 battle1:W1', text)
        self.assertNotIn('stop?', text)
        self.assertNotIn('defender_skill', rs.table({'s': [rs.Row('s', 'b', 'turn', 'played', 'sent 1', rs.SAME, ['expected stop'])]}))

    def test_the_plan_copy_has_empty_solver_fields_unless_the_old_rig_is_asked_for(self):
        import json
        import tempfile
        import turn_replay as tr

        class Move:
            def __init__(self, name, options):
                self.name, self.options, self.kind, self.plan, self.folder = name, options, 'spin', None, None

        moves = [(Move('a', ['--first-wave-have=d,l', '--first-combos=5+']), {}), (Move('b', ['--clear-all=f']), {})]
        with tempfile.TemporaryDirectory() as folder:
            plan, data, notes = tr.plan_for(moves, [1, 2], Path(folder))
            self.assertEqual([(w['mode'], w['solver']) for w in data['waves'][:3]], [('ordinary', {}), ('ordinary', {}), ('agent', {})])
            plan, data, notes = tr.plan_for(moves, [1, 2], Path(folder), live_options=True)
            self.assertEqual(data['waves'][0]['solver'], {'first-wave-have': 'd,l', 'first-combos': '5+'})
            self.assertEqual(data['waves'][1]['solver'], {'clear-all': 'f'})

    def test_every_option_a_dry_try_asked_for_belongs_to_the_wave_of_the_next_sent_move(self):
        import defender_eval as ev

        class T:
            def __init__(self, name, order, options, kind='spin'):
                self.name, self.order, self.options, self.kind = name, order, options, kind

        dry, sent, later = T('d1', 1, ['--dry', '--first-wave-have=d,l']), T('m1', 2, ['--first-combos=5+']), T('m2', 5, [])
        battle = [dry, sent, T('d2', 4, ['--dry', '--clear-all=f']), later]
        asked = ev.asked_options(battle, [(sent, {}), (later, {})], [1, 2])
        self.assertEqual(asked, {1: ['--first-wave-have=d,l', '--first-combos=5+'], 2: ['--clear-all=f']})
        hand = T('h', 9, [], kind='drag')
        self.assertEqual(ev.asked_options([hand], [(hand, {})], [1]), {1: None})

    def test_recording_ends_is_not_better_and_not_hidden(self):
        import turn_replay as tr
        verdict, note = tr.classify_stop('recording ends: x', 3, 3, {}, {})
        self.assertEqual(verdict, rs.SAME)                                  # every recorded move was played
        self.assertIn('what it would do next is not shown', note)
        self.assertEqual(tr.classify_stop('recording ends: scene has no gate frame', 1, 3, {}, {})[0], rs.CANNOT)

    def test_a_solver_timeout_of_the_replay_is_cannot_replay(self):
        import turn_replay as tr
        self.assertEqual(tr.classify_stop('solver_timeout', 0, 3, {}, {})[0], rs.CANNOT)   # wall clock, machine dependent

    def test_each_loop_of_the_replay_has_120_s_for_a_search(self):
        """Issue #154: the battles had it, the saved loops (live_loops) had the live limit of 20 s. Both go through this function."""
        import turn
        import turn_replay as tr
        asked = []
        with tempfile.TemporaryDirectory() as run, patch.object(turn, 'main', lambda args: asked.append(turn.options(args).solver_seconds)):
            ref = Path(run) / 'ref.png'
            ref.write_bytes(b'x')
            tr.run_turns_main([run, '--wave-ref', str(ref), '--max-turns', '1'], device(), dict(serial=SERIAL), None)
        self.assertEqual(asked, [120])

    def test_a_wave_above_the_plan_is_cannot_replay_not_a_stop(self):
        import turn_replay as tr
        data = {'waves': [{}] * 5}
        self.assertFalse(tr.beyond_plan(5, data))
        self.assertTrue(tr.beyond_plan(6, data))

    def test_the_stop_names_the_scene_it_belongs_to(self):
        import turn_replay as tr
        moves = [(rs.Turn(name=n), None) for n in ('v1', 'v2', 'b3w3')]
        self.assertEqual(tr.stop_scene(moves, 0, 1), ('at', 'v2'))       # one move sent, a pre-touch stop is at the next scene
        self.assertEqual(tr.stop_scene(moves, 2, 0), ('at', 'b3w3'))     # a pre-touch stop at the scene itself
        self.assertIsNone(tr.stop_scene(moves, 1, 2))                    # after the last recorded move
        # a post_release stop belongs to the move that was just sent (round 2 L1: `wave_transition (at t3)` after t2 sent the reader to the wrong frame)
        self.assertEqual(tr.stop_scene(moves, 0, 1, 'post_release:wave_transition'), ('after', 'v1'))
        self.assertEqual(tr.stop_scene(moves, 1, 1, 'drag_uncertain_do_not_resend: post_release:hp_hud_changed'), ('after', 'v2'))
        self.assertEqual(tr.stop_scene(moves, 0, 0, 'post_release:x'), ('at', 'v1'))     # nothing was sent: the scene itself

    def test_the_plans_that_turn_py_wrote_are_checked(self):
        import tempfile
        import turn_replay as tr
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            loop = work / 'turn-loop-abc'
            loop.mkdir()
            (loop / 'turn-001.log').write_text(plan_text(2), encoding='utf-8')   # first=2 against a board that gives 1
            (loop / 'turns.jsonl').write_text('{"image": "turn-001.png", "flags": ["--first-combos=2+"], "down_attempted": true}\n', encoding='utf-8')
            dev = fd.FakeDevice([], serial=SERIAL)

            def centre(x, y):
                return drag.BOARD_LEFT + drag.CELL * x + 90, drag.BOARD_TOP + drag.CELL * y + 90
            dev.drags.append(fd.Drag('t', events=[(0.0, 'd', *centre(0, 0)), (0.1, 'm', *centre(1, 0)), (0.2, 'u', 0, 0)]))
            broken = tr.check_turn_plans(work, dev)
            self.assertTrue(any('re-simulation' in b for b in broken), broken)
            (loop / 'turn-001.log').write_text(plan_text(1), encoding='utf-8')
            (loop / 'turns.jsonl').write_text('{"image": "turn-001.png", "flags": ["--first-combos=1+"], "down_attempted": true}\n', encoding='utf-8')
            self.assertEqual(tr.check_turn_plans(work, dev), [])
            (loop / 'turn-002.log').write_text(plan_text(1, extra='[TOS] CLEAR_ALL=Fire:3/7 MISS' + chr(10)), encoding='utf-8')   # a plan that turn.py refused
            with (loop / 'turns.jsonl').open('a', encoding='utf-8') as out:
                out.write('{"image": "turn-002.png", "flags": ["--clear-all=f"], "down_attempted": false}' + chr(10))
            self.assertEqual(tr.check_turn_plans(work, dev), [])   # a refused plan is not a broken constraint
            dev.drags[0].events[1] = (0.1, 'm', *centre(1, 1))   # the finger went elsewhere
            self.assertTrue(any('touch stream' in b for b in tr.check_turn_plans(work, dev)))


if __name__ == '__main__':
    unittest.main()
