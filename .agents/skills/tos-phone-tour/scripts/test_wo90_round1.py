"""Work order 90, review round 1 (REVIEW-90-FINDINGS-r1.md): regression tests of the High and Medium findings. No device."""
import contextlib
import copy
import io
import os
import shutil
import subprocess as sp
import tempfile
import functools
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cv2

import defender
import defender_list as dl
import outline_play as op
import special_cells
import spin_one
import status
import team_profile
import turn
import wave_change as wc

HERE = Path(__file__).resolve().parent
FX = HERE / 'fixtures' / 'wo90'
PROFILE = team_profile.load(team_profile.path_of('1-28'))


def without_shape_grey_b(test):
    """Work order 114: the greyed STRICT shape plate (木法沙) has a template now (shape_grey_b). The tests that pin the path of an UNKNOWN icon with a name read the same frames with
    that template taken out (defender_eval.without): the path is still there for another icon that no template names."""
    @functools.wraps(test)
    def run(*args, **kwargs):
        import defender_eval
        with defender_eval.without({'shape_grey_b'}):
            return test(*args, **kwargs)
    return run


def outline(name):
    return cv2.imread(str(FX / 'outline' / f'{name}.png'))


class H1UnknownIconWithAName(unittest.TestCase):
    """High 1: the name path lifted the whole `unknown` stop, also for a side strip with a mark of 7 combos (c1w5, 12-14 afternoon battle 1 wave 5)."""

    @without_shape_grey_b
    def test_the_recorded_frame_with_a_side_mark_is_refused_with_the_name(self):
        frame = cv2.imread(str(FX / 'review' / 'c1w5.png'))
        reading = defender.read(frame)
        self.assertEqual((reading.kind, reading.flags, reading.marks), ('unknown', (), ()))   # what the review found: no mark, no flag
        d, why = op.decide(PROFILE, True, reading, '雲陽', frame)
        self.assertIsNone(d)
        self.assertIn('strip at the left edge is not quiet', why)

    @without_shape_grey_b
    def test_an_unknown_icon_needs_the_frame(self):
        reading = defender.read(outline('b6w1'))
        self.assertIsNone(op.decide(PROFILE, True, reading, '木法沙', None)[0])
        self.assertIsNotNone(op.decide(PROFILE, True, reading, '木法沙', outline('b6w1'))[0])   # the recorded 木法沙 frames still pass

    @without_shape_grey_b
    def test_two_cd_labels_a_second_icon_and_a_mark_conflict_are_refused(self):
        frame = outline('b6w1')
        for why in ('two CD labels', 'no single CD label', 'plate_a and the second icon sticky@slot2 cannot both hold: x', 'the icon plate_a with an hourglass side mark (time cut)'):
            reading = defender.Reading('unknown', '', (), 0.4, 0.1, why=why)
            self.assertIsNone(op.decide(PROFILE, True, reading, '木法沙', frame)[0], why)
        reading = defender.read(frame)
        with patch.object(defender, 'read_second', return_value=defender.Reading('sticky', '', (), 1.0, 0.1, 'x')):
            d, why = op.decide(PROFILE, True, reading, '木法沙', frame)
        self.assertIsNone(d)
        self.assertIn('second icon', why)
        with patch.object(defender, 'locate_cd', return_value=(None, 0.2)):
            self.assertIsNone(op.decide(PROFILE, True, reading, '木法沙', frame)[0])

    @without_shape_grey_b
    def test_a_side_mark_that_was_read_is_refused_on_the_unknown_path(self):
        frame = outline('b6w1')
        mark = defender.Reading('combo_floor', '7', ('--total-combos=7+',), 1.0, 0.1, 'x')
        mark.marks = ('combo_floor:7@side',)
        with patch.object(defender, 'read_side', return_value=([mark], None)):
            self.assertIn('side mark', op.decide(PROFILE, True, defender.read(frame), '木法沙', frame)[1])


class H2ExitThree(unittest.TestCase):
    """High 2: after a move with exit 3 there was no STATUS line and no pending read."""

    def test_a_touch_leaves_a_pending_state_even_in_a_fresh_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            wc.mark_touch(tmp)
            self.assertIsNotNone(wc.pending(tmp))
            arena = dict(defender='光符石護盾10粒', arena=True, use_ignores=False)
            with self.assertRaisesRegex(turn.Stop, 'read_defender'):
                spin_one.read_pending(Path(tmp), arena)   # the next arena move is refused, with or without a name

    def test_a_frame_after_the_move_that_is_judged_no_clears_it_and_a_change_makes_it_a_read(self):
        a = FX / 'outline' / 'b3w2.png'
        b = FX / 'outline' / 'b6w1.png'
        with tempfile.TemporaryDirectory() as tmp:
            image_a, image_b = cv2.imread(str(a)), cv2.imread(str(b))
            wc.mark_touch(tmp)
            v, state = wc.update(tmp, image_a, before=image_a)   # spin.sh gives the reference frame of the move: the same enemy
            self.assertEqual(v.changed, 'no')
            self.assertIsNone(wc.pending(tmp))
            wc.mark_touch(tmp)
            v, state = wc.update(tmp, image_b, before=image_a)   # another enemy
            self.assertEqual((v.changed, state['pending_read'], state['touch_pending']), ('yes', True, False))
            self.assertIsNotNone(wc.pending(tmp))

    def test_acknowledge_clears_both(self):
        with tempfile.TemporaryDirectory() as tmp:
            wc.mark_touch(tmp)
            wc.acknowledge(tmp, 'unlisted')
            self.assertIsNone(wc.pending(tmp))

    def test_a_move_refused_before_the_touch_leaves_nothing_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            wc.mark_touch(tmp)
            wc.clear_touch(tmp)
            self.assertIsNone(wc.pending(tmp))

    def test_a_result_screen_clears_the_touch_and_a_banner_without_a_state_makes_a_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            wc.mark_touch(tmp)
            text, lines = status.wave_signal(tmp, None, None, {}, 'result')
            self.assertTrue(text.startswith('wave_changed=no'))
            self.assertIsNone(wc.pending(tmp))
        with tempfile.TemporaryDirectory() as tmp:   # Low: no state file before
            text, lines = status.wave_signal(tmp, None, None, {'transition': True}, 'other')
            self.assertTrue(text.startswith('wave_changed=unsure'))
            self.assertIsNotNone(wc.pending(tmp))

    def test_the_move_marks_the_touch_before_the_drag_and_clears_it_only_for_exit_1(self):
        source = (HERE / 'spin_one.py').read_text(encoding='utf-8')
        mark, execute = source.index('wave_change.mark_touch(folder)'), source.index('code = drag.execute_plan')
        self.assertLess(mark, execute)
        self.assertIn('if arena[\'arena\'] and code == 1:', source)


class M1SideMarkOnTheIconPath(unittest.TestCase):
    def test_the_flag_of_the_side_mark_is_merged_into_the_options(self):
        frame = outline('b3w2')
        d = spin_one.outline_decision(PROFILE, dict(defender=None, arena=True, use_ignores=True), frame)
        self.assertEqual(d.flags, ('--total-combos=6+',))
        self.assertIn('--total-combos=6+', spin_one.outline_options(['--max-moves=32'], d))
        self.assertEqual(spin_one.outline_options(['--max-moves=32', '--total-combos=8+'], d).count('--total-combos=8+'), 1)   # the higher floor wins
        self.assertEqual(spin_one.outline_options(['--max-moves=32'], None), ['--max-moves=32'])

    def test_a_conflicting_flag_is_a_stop(self):
        d = spin_one.outline_decision(PROFILE, dict(defender=None, arena=True, use_ignores=True), outline('b3w2'))
        with self.assertRaisesRegex(turn.Stop, 'defender_skill_conflict'):
            spin_one.outline_options(['--first-combos=max'], d)


class M2SpinShNames(unittest.TestCase):
    """Medium 2: spin.sh refused every Chinese name (`[[:cntrl:]]` matches its bytes under LC_ALL=C)."""

    def run_spin(self, *args):
        bash = shutil.which('bash')
        if not bash:
            self.skipTest('no bash')
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, TOS_SERIAL='parser-test-serial')   # snap.sh needs a serial before it parses; the device step comes after the parser and fails there
            run = sp.run([bash, str(HERE / 'spin.sh'), tmp, 'try1', *args], stdout=sp.PIPE, stderr=sp.STDOUT, env=env, timeout=60)
            return run.stdout.decode('utf-8', 'replace')

    def test_chinese_names_pass_the_parser(self):
        for name in ('木法沙', '洛基', '毛倡妓', '罪愆篡改 ‧ 洛基', 'shape-strict', 'unlisted'):
            self.assertNotIn('Invalid value for --defender', self.run_spin('--dry', '--defender', name), name)
            self.assertNotIn('Invalid value for --defender', self.run_spin('--dry', f'--defender={name}'), name)

    def test_a_name_with_an_equals_sign_is_refused(self):
        self.assertIn('Invalid value for --defender', self.run_spin('--dry', '--defender', 'a=b'))


class M3TheReadIsAStepOfItsOwn(unittest.TestCase):
    def test_a_command_line_with_a_name_never_passes_a_pending_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            wc.save_state(tmp, dict(wave_seen=3, pending_read=True, defender='光符石護盾10粒', fp=None, last='wave_changed=yes'))
            arena = dict(defender='光符石護盾10粒', arena=True, use_ignores=False)
            for _ in range(2):   # the same fixed command line, twice
                with self.assertRaisesRegex(turn.Stop, 'read_defender.*status.py --capture --run RUN_DIR --defender NAME'):
                    spin_one.read_pending(Path(tmp), arena)
            self.assertIsNotNone(wc.pending(tmp))

    def test_the_read_step_clears_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            wc.save_state(tmp, dict(wave_seen=3, pending_read=True, defender=None, fp=None, last='x'))
            with contextlib.redirect_stdout(io.StringIO()) as out:   # work order 118: the real read step (this line was dead code)
                self.assertEqual(status.main([str(FX / 'outline' / 'b6w1.png'), '--run', tmp, '--defender', '木法沙']), 0)
            self.assertNotIn('READ_NOT_RECORDED', out.getvalue())
            self.assertEqual(wc.load_state(tmp)['defender'], '木法沙')
            spin_one.read_pending(Path(tmp), dict(defender=None, arena=True, use_ignores=False))   # allowed now


class M4BrightPlate(unittest.TestCase):
    def test_a_name_needs_the_proven_greyed_plate(self):
        frame = outline('b3w2')
        for ignored in ((), ('puzzle:sign',)):
            reading = defender.Reading('puzzle', '', (), 0.9, 0.1, 'x', ignored=ignored)
            d, why = op.decide(PROFILE, True, reading, '洛基', frame)
            self.assertIsNone(d, ignored)
            self.assertIn('not greyed', why)
        grey = defender.Reading('puzzle', '', (), 0.9, 0.1, 'x', ignored=('puzzle:proven',))
        self.assertIsNotNone(op.decide(PROFILE, True, grey, '洛基', frame)[0])
        self.assertIsNotNone(op.decide(PROFILE, True, defender.read(frame), '洛基', frame)[0])   # the recorded greyed plate with its side mark


class M5OutlineAndShockedRune(unittest.TestCase):
    def test_spin_refuses_dissolve_later_on_an_outline_board(self):
        d = spin_one.outline_decision(PROFILE, dict(defender='木法沙', arena=True, use_ignores=True), outline('b7w1'))
        self.assertIsNotNone(d)
        with self.assertRaisesRegex(turn.Stop, 'outline_with_shocked_rune'):
            spin_one.outline_options(['--dissolve-later=4,4', '--first-wave-no=d'], d)

    def test_turn_refuses_it_inside_the_scope_only(self):
        a = SimpleNamespace(dissolve_later='4,4')
        d, _ = op.decide(PROFILE, True, defender.read(outline('b3w2')), None, outline('b3w2'))
        with special_cells.outline_scope(d):
            with self.assertRaisesRegex(turn.Stop, 'outline_with_shocked_rune'):
                turn.outline_with_shocked(a)
        turn.outline_with_shocked(a)   # no outline decision: no refusal here (the shocked rune is the old way)
        with special_cells.outline_scope(d):
            turn.outline_with_shocked(SimpleNamespace(dissolve_later=None))


class M6NameAgainstIcon(unittest.TestCase):
    def test_the_move_time_defender_contradicts_the_clear_all_icon(self):
        e = dl.lookup('毛倡妓')
        self.assertEqual(dl.contradicts(e, ('--clear-all=l',)), ['--clear-all=l'])
        self.assertEqual(dl.contradicts(e, ('--first-wave-no=l',)), [])
        self.assertEqual(dl.contradicts(dl.lookup('洛基'), ('--total-combos=6+',)), [])   # an entry without flags says nothing about the target
        self.assertEqual(dl.contradicts(dl.lookup('魯迪烏斯'), ('--first-wave-no=l',)), [])
        self.assertEqual(dl.contradicts(dl.lookup('鐵拐李'), ('--total-combos=6+',)), [])

    def args(self, name):
        return SimpleNamespace(wave=2, team=PROFILE, use_team_ignores=False, defender_pending=name, flags=[], move_time=None, time_cut_ms=None, wave_move_time=None,
                               stage=dict(waves=[1, 2, 3, 4, 5]), wave_outline={})

    def test_a_combo_side_mark_is_an_added_demand_not_a_contradiction(self):
        """Review 90 round 2 (Medium): the mark of at least 7 combos runs on for waves after 鈴子; a named defender under it is not a clash and keeps the floor."""
        e = dl.lookup('魯迪烏斯')
        self.assertEqual(dl.contradicts(e, ('--first-wave-no=l', '--total-combos=7+')), [])
        reading = defender.Reading('first_no', 'l', ['--first-wave-no=l', '--total-combos=7+'], 1.0, 0.1, 'crest', marks=('combo_floor:7@side',))
        with patch.object(defender, 'read', return_value=reading), patch('sys.stderr', new=open(os.devnull, 'w')):
            flags = turn.defender_flags(self.args('魯迪烏斯'), None, {}, {})
        self.assertIn('--total-combos=7+', flags)
        self.assertIn('--first-wave-no=l', flags)

    def test_the_stop_text_never_tells_the_operator_to_drop_the_floor(self):
        reading = defender.Reading('clear_all', 'l', ['--clear-all=l', '--total-combos=7+'], 1.0, 0.1, 'cross', marks=('combo_floor:7@side',))
        with patch.object(defender, 'read', return_value=reading), patch('sys.stderr', new=open(os.devnull, 'w')):
            with self.assertRaises(turn.Stop) as caught:
                turn.defender_flags(self.args('毛倡妓'), None, {}, {})
        text = str(caught.exception)
        self.assertIn('defender_list_conflict:move-time-light', text)
        self.assertIn('--clear-all=l', text)
        self.assertNotIn('adds --total-combos', text)   # only the real clash is named
        self.assertIn('KEEP every --total-combos=N+', text)

    def test_turn_stops_on_a_contradiction(self):
        a = SimpleNamespace(wave=2, team=PROFILE, use_team_ignores=False, defender_pending='毛倡妓', flags=[], move_time=None, time_cut_ms=None, wave_move_time=None,
                            stage=dict(waves=[1, 2, 3, 4, 5]), wave_outline={})
        reading = defender.Reading('clear_all', 'l', ['--clear-all=l'], 1.0, 0.1, 'cross')
        with patch.object(defender, 'read', return_value=reading), patch('sys.stderr', new=open(os.devnull, 'w')):
            with self.assertRaisesRegex(turn.Stop, 'plan_handoff:defender_list_conflict:move-time-light'):
                turn.defender_flags(a, None, {}, {})


class LowTexts(unittest.TestCase):
    def test_list_facts_of_the_review(self):
        data = dl.load()
        disguise = dl.entry(data, 'disguise-runes')
        self.assertNotIn('clear_all:d', disguise['icons'])   # the reader says unknown on the recorded frames
        self.assertIn('黑嘉嘉', dl.entry(data, 'clear-all-shield')['move']['instruction'])   # a clear-all Dark may be the disguise
        moon = dl.lookup('月讀')
        self.assertEqual((moon['key'], moon['move']['status']), ('tsukuyomi', 'text only'))   # never played with the flag
        self.assertNotIn('月讀', ' '.join(dl.entry(data, 'first-no-colour')['names']))
        shock = ' '.join(dl.entry(data, 'shock-first-no')['lessons'])
        self.assertNotIn('mechanism proven', shock)


if __name__ == '__main__':
    unittest.main()
