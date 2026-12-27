"""Work order 126 (issues #80, #83; needed by #82): the wave signal reads every HP bar, a bar that ended is its own answer, the planning capture is compared with the last judged frame,
drag.py refuses a typed plan on a selection prompt and reads the one wave signal after an uncertain release. No device: the bar crops of fixtures/wo117, the arena pictures of
fixtures/wo90/outline, a plain board and the fake phone of fake_device.py. The class Recorded needs the recordings of the main folder (it skips without them)."""
import contextlib
import io
import json
from pathlib import Path
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import drag
import enemy
import fake_device
import make_wo118_fixtures as fx
import ocr_cache
import replay126
import replay_session
import spin_one
import status
import turn
import wave_change as wc

ocr_cache.install()
HERE = Path(__file__).resolve().parent
BARS = HERE / 'fixtures' / 'wo117'
OUTLINE = HERE / 'fixtures' / 'wo90' / 'outline'
ARENA = dict(defender=None, arena=True, use_ignores=False)
BATTLE = dict(warnings=[], result=False, dialog=[], buttons=[], transition=False, hp=(900, 1000), enemy_cd=[1], cd_complete=True, wave_counters=[])


def frame(bars='one_a100', art=45, rows=0, arena=False, board=True):
    """A battle frame: the HP bars of the fixture BARS (None: no bar), an enemy picture of the colour ART whose first ROWS grid rows (of 14) have another colour, a plain board."""
    out = np.full((1170, 540, 3), 45, np.uint8)
    out[150:420] = art
    if rows:
        out[150:150 + round(rows * 290 / 14)] = 230
    if bars:
        out[424:458, 88:456] = cv2.imread(str(BARS / f'bars-{bars}.png'))
    if board:
        out[620:1070] = cv2.imread(str(HERE / 'fixtures' / 'turn-plain.png'))
    return wc_arena(out) if arena else out


def wc_arena(image):
    out = image.copy()
    out[wc.ARENA_AT] = cv2.imread(str(wc.ARENA_MARK))
    return out


def with_fill(image, percent):
    """IMAGE with its one lower bar filled to PERCENT."""
    out = image.copy()
    (x0, x1, _), = enemy.hp_bars(out)
    out[447:451, x0 + round((x1 - x0) * percent / 100):x1] = (12, 13, 12)
    return out


def picture(name):
    return cv2.resize(cv2.imread(str(OUTLINE / f'{name}.png')), (540, 1170), interpolation=cv2.INTER_AREA)


def raw(image):
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()


def judge(before, after, **how):
    return wc.judge_frames(before, after, **how)


def read_step(folder, image, icon=None):
    """What the read step leaves in the run folder: the frame is judged and kept, the defender is named (status.wave_signal on a settled battle screen)."""
    wc.update(folder, image, arena=True, icon=icon)
    wc.acknowledge(folder, 'unlisted')


class EveryBar(unittest.TestCase):
    def test_each_enemy_gives_every_bar(self):
        self.assertEqual(enemy.hp_stack(frame('two_a81')), [(111, 429, 100, 81)])
        self.assertEqual(enemy.hp_stack(frame('one_a100')), [(111, 429, 100, None)])
        self.assertEqual(enemy.hp_stack(frame('one_b5')), [(106, 435, 5, None)])
        self.assertEqual([(lower, upper) for _, _, lower, upper in enemy.hp_stack(frame('video_a'))], [(100, '?')])   # something is above the bar that is not readable
        self.assertEqual([(lower, upper) for _, _, lower, upper in enemy.hp_stack(frame('alone_pair'))], [(100, None), (100, None)])
        self.assertEqual(enemy.hp_stack(frame(None)), [])

    def test_a_piece_of_a_bar_is_a_question_mark_never_a_number(self):
        for name in ('glow_left', 'glow_right'):   # gods-night/pc/w9l and w9g: a glow over two full bars
            for _, _, lower, upper in enemy.hp_stack(frame(name)):
                self.assertIn('?', (lower, upper), name)

    def test_the_text_for_a_person_has_the_numbers_of_the_signal_and_completes_the_others(self):
        """Issue #80: `?` of enemy.hp_stack (the wave signal) can be a number in enemy.hp_text (from the two ends of the bar), and no number is another one."""
        for name, signal, text in (('two_a81', '81%+100%', '81%+100%'), ('two_a11', '11%+100%', '11%+100%'), ('one_a100', '100%', '100%'), ('one_b5', '5%', '5%'), ('alone_pair', '100%,100%', '100%,100%'),
                                   ('video_a', '?+100%', '81%+100%'), ('glow_left', '?+?', '100%+100%'), ('glow_right', '?+100%', '100%+100%'), ('one_glow22', '?', '21%')):
            self.assertEqual((enemy.text_of(enemy.hp_stack(frame(name))), enemy.hp_text(frame(name))), (signal, text), name)
        self.assertIsNone(enemy.hp_text(frame(None)))

    def test_the_fingerprint_keeps_every_bar_and_a_state_of_before_still_loads(self):
        print_ = wc.fingerprint(frame('two_a81'))
        self.assertEqual((print_['bars'], print_['stack']), ([[111, 429, 100]], [[100, 81]]))
        json.dumps(print_)   # plain data
        old = {k: v for k, v in print_.items() if k != 'stack'}
        self.assertEqual(wc.stack_of(old), [(111, 429, 100, None)])   # one readable bar for each enemy: what the signal assumed before
        self.assertEqual(wc.stack_of(print_), [(111, 429, 100, 81)])


class WaveSignal(unittest.TestCase):
    """`yes` needs EVERY bar full and readable; a bar that ended is its own answer; a bar that cannot be read is never `same`."""

    def test_a_damaged_upper_bar_is_never_a_new_wave(self):
        """Issue #80: the lower bar of a two-bar enemy is full all the time. With another picture (an effect round the boss: diva/hl/q02 to q03) the old signal said `yes`."""
        before, after = frame('two_a81', art=20), frame('two_a40', art=200)
        verdict = judge(before, after)
        self.assertEqual((verdict.changed, verdict.code), ('unsure', 'picture'))
        self.assertIn('a bar is damaged', verdict.reason)
        lower_only = lambda image: {k: v for k, v in wc.fingerprint(image).items() if k != 'stack'}   # noqa: E731  the signal of before: the lower bar alone
        self.assertEqual(wc.judge(lower_only(before), lower_only(after)).changed, 'yes')
        self.assertEqual(judge(frame('one_c100', art=20), frame('two_a40', art=200)).changed, 'unsure')   # also at another place
        self.assertEqual(judge(frame('two_a81', art=20), frame('two_b100', art=200)).changed, 'yes')      # two full bars and another picture: a new wave

    def test_a_bar_that_cannot_be_read_is_never_a_new_wave_and_never_same(self):
        for name in ('video_a', 'glow_right', 'glow_left'):
            with self.subTest(name):
                self.assertEqual(judge(frame('two_a81', art=20), frame(name, art=200)).changed, 'unsure')
                verdict = judge(frame('two_a81'), frame(name))
                self.assertEqual(verdict.sub_wave, 'unknown')
                self.assertIn('cannot be read after the move', verdict.sub_reason)
                self.assertNotEqual(judge(frame(name), frame('two_a81')).sub_wave, 'same')
        verdict = judge(frame('two_a81'), frame('video_a'))   # the same place and the same picture: the wave did not change, the bar says unknown
        self.assertEqual((verdict.changed, verdict.text()), ('no', 'wave_changed=no sub_wave=unknown'))

    def test_a_bar_that_ended_is_its_own_answer(self):
        verdict = judge(frame('two_a11'), frame('one_a100'))   # sat-1212/relic: the upper bar is gone, the lower one is full
        self.assertEqual((verdict.changed, verdict.sub_wave, verdict.bar_changed), ('no', 'ended', True))
        self.assertEqual(verdict.text(), 'wave_changed=no bar_changed=yes sub_wave=ended')
        self.assertIn('upper bar', verdict.sub_reason)
        verdict = judge(with_fill(frame(), 30), frame())       # one bar that is full again
        self.assertEqual((verdict.changed, verdict.sub_wave, verdict.bar_changed), ('no', 'ended', True))
        verdict = judge(with_fill(frame(), 30), with_fill(frame(), 0))
        self.assertEqual((verdict.changed, verdict.sub_wave, verdict.text()), ('no', 'ended', 'wave_changed=no sub_wave=ended'))   # an empty bar

    def test_one_enemy_less_is_an_ended_bar_in_the_same_wave(self):
        two = wc.fingerprint(frame('alone_pair'))
        one = dict(two, bars=[two['bars'][0][:2] + [40]], stack=[[40, None]])
        verdict = wc.judge(two, one)
        self.assertEqual((verdict.changed, verdict.code, verdict.sub_wave), ('no', 'fewer', 'ended'))
        full = dict(two, bars=two['bars'][:1], stack=two['stack'][:1])
        self.assertEqual(wc.judge(two, full).changed, 'unsure')   # every survivor full: a new wave with fewer enemies looks like this

    def test_a_bar_that_fell_says_nothing_and_a_full_bar_after_a_move_is_unknown(self):
        verdict = judge(frame('two_a81'), frame('two_a40'))
        self.assertEqual((verdict.changed, verdict.sub_wave, verdict.text()), ('no', 'same', 'wave_changed=no'))
        self.assertEqual(judge(frame('two_a40'), frame('two_a81')).sub_wave, 'unknown')   # a bar that rose
        moved = judge(frame(), frame())
        self.assertEqual((moved.sub_wave, moved.text()), ('unknown', 'wave_changed=no sub_wave=unknown'))
        still = judge(frame(), frame(), moved=False)   # two captures of a screen that nobody touched
        self.assertEqual((still.sub_wave, still.text()), ('same', 'wave_changed=no'))

    def test_a_new_wave_says_nothing_about_the_bars_of_the_old_one(self):
        verdict = judge(frame('one_a100', art=20), frame('one_c100', art=200))
        self.assertEqual((verdict.changed, verdict.text()), ('yes', 'wave_changed=yes'))
        self.assertIsNone(wc.judge(None, wc.fingerprint(frame())).sub_wave)   # nothing was compared

    def test_in_the_arena_the_next_bar_and_an_unreadable_bar_ask_for_a_read(self):
        self.assertEqual(judge(frame('two_a11'), frame('one_a100')).changed, 'no')
        gone = judge(frame('two_a11'), frame('one_a100'), arena=True)
        self.assertEqual((gone.changed, gone.code, gone.bar_changed, gone.sub_wave), ('unsure', 'refill', True, 'ended'))
        self.assertIn('upper bar', gone.reason)
        refill = judge(with_fill(frame(), 30), frame(), arena=True)
        self.assertEqual((refill.changed, refill.code), ('unsure', 'refill'))
        self.assertIn('a damaged bar is back at full with the same picture', refill.reason)
        self.assertEqual(judge(with_fill(frame(), 60), with_fill(frame(), 30), arena=True).changed, 'no')
        hidden = judge(frame('two_a81'), frame('video_a'), arena=True)   # after a move a bar that cannot be read cannot show that it is full again
        self.assertEqual((hidden.changed, hidden.code), ('unsure', 'unread'))
        self.assertEqual(judge(frame('video_a'), frame('two_a40'), arena=True).changed, 'unsure')

    def test_two_captures_of_a_still_screen_may_both_hide_a_bar_but_not_one_of_them(self):
        self.assertEqual(judge(frame('video_a'), frame('video_a'), arena=True, moved=False).changed, 'no')
        self.assertEqual(judge(frame('two_a81'), frame('video_a'), arena=True, moved=False).changed, 'unsure')
        self.assertEqual(judge(frame('video_a'), frame('two_a81'), arena=True, moved=False).changed, 'unsure')
        for moved in (True, False):   # no bar on either frame (a shield or a glow over the bar): the signal never says `no` (only capture_check has a rule for it)
            for arena in (True, False):
                none = judge(frame(None), frame(None), arena=arena, moved=moved)
                self.assertEqual((none.changed, none.code, none.sub_wave), ('unsure', 'bars', 'unknown'))
        self.assertEqual(judge(frame(None), frame(), arena=True, moved=False).changed, 'unsure')
        self.assertEqual(judge(frame(), frame(None), arena=True, moved=False).changed, 'unsure')

    def test_status_prints_the_answer_of_the_bars(self):
        with patch.object(turn, 'scan', return_value=dict(BATTLE)), patch.object(status, 'read_board', return_value=('ordinary', None)):
            line = status.build(frame('one_a100'), None, before=frame('two_a11'))
            self.assertTrue(line.startswith('STATUS wave_changed=no bar_changed=yes sub_wave=ended hp='), line)
            self.assertIn(' enemy_hp=100% ', line)
            line = status.build(frame('video_a'), None, before=frame('two_a81', rows=0))
            self.assertIn(' enemy_hp=81%+100% ', line)   # issue #80: the text for a person; the signal still says that it cannot read the bar
            self.assertIn(' sub_wave=unknown ', line)
            with tempfile.TemporaryDirectory() as tmp:
                first = frame('two_a81')
                moved = frame('two_a40')
                moved[620:1070] = moved[620:1070, ::-1]   # the board changed: a move was played
                status.build(first, None, run_dir=tmp)
                line = status.build(moved, None, before=first, run_dir=tmp)
                self.assertTrue(line.startswith('STATUS wave_changed=no wave_seen=1 hp='), line)
                full = frame('two_b100')
                line = status.build(full, None, before=full, run_dir=tmp)   # a dry run: the board did not change, so a full bar is no doubt
                self.assertTrue(line.startswith('STATUS wave_changed=no wave_seen=1 hp='), line)
                self.assertEqual(wc.load_state(tmp)['fp']['stack'], [[100, 100]])


class CaptureCheck(unittest.TestCase):
    """Issue #83: the planning capture against the last judged frame of the run folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name)

    def check(self, image, was='five_colour', now='five_colour'):
        with patch.object(wc, 'icon_of', return_value=now):
            return wc.capture_check(self.run_dir, image)

    def shares(self):
        return {rows: wc.judge_frames(frame(), frame(rows=rows)).share for rows in (2, 3, 4)}

    def test_the_test_pictures_lie_where_the_tests_say(self):
        got = self.shares()
        self.assertLessEqual(got[2], enemy.SAME_SHARE)
        self.assertTrue(enemy.SAME_SHARE < got[3] < enemy.NEW_SHARE, got)
        self.assertGreaterEqual(got[4], enemy.NEW_SHARE)

    def test_the_same_enemy_goes_on_and_another_enemy_stops(self):
        read_step(self.run_dir, frame(), icon='five_colour')
        self.assertIsNone(self.check(frame()))
        self.assertIsNone(self.check(frame(rows=2)))                    # an idle animation
        self.assertIsNone(self.check(with_fill(frame(), 40)))           # a hit from outside the tools on the same enemy
        why = self.check(frame(rows=6))
        self.assertIn('does not show the enemy of the last judged frame', why)
        self.assertIn('wave_changed=yes', why)
        self.assertIn('another line-up', self.check(frame('one_c100')))   # a bar at another place
        self.assertIn('wave_changed=unsure', self.check(frame(None)))     # the bar was readable and is not now

    def test_a_stop_writes_nothing_and_the_read_step_opens_it(self):
        read_step(self.run_dir, frame(), icon='five_colour')
        before = wc.path_of(self.run_dir).read_bytes()
        other = frame('one_c100', art=200)
        self.assertIsNotNone(self.check(other))
        self.assertIsNotNone(self.check(other))                          # every capture, until the read step
        self.assertEqual(wc.path_of(self.run_dir).read_bytes(), before)
        self.assertIsNone(wc.unread(self.run_dir))                       # the state file alone says nothing: the picture is the witness
        read_step(self.run_dir, other, icon='combo_floor:6')
        self.assertIsNone(self.check(other, now='combo_floor:6'))
        self.assertEqual(wc.load_state(self.run_dir)['wave_seen'], 2)

    def test_a_bar_that_is_full_again_and_an_upper_bar_that_is_gone_stop(self):
        read_step(self.run_dir, with_fill(frame(), 30), icon='five_colour')
        self.assertIn('back at full', self.check(frame()))
        read_step(self.run_dir, frame('two_a11'), icon='five_colour')
        self.assertIsNone(self.check(frame('two_a11')))
        self.assertIn('upper bar', self.check(frame('one_a100')))

    def test_between_the_picture_limits_the_icon_is_the_second_witness(self):
        read_step(self.run_dir, frame(), icon='five_colour')
        moving = frame(rows=3)                                           # plates that turn round the defender: sat-1212/b2/w1m2, 0.24 of the cells
        self.assertIsNone(self.check(moving, now='five_colour'))
        for now in ('unknown', None, 'combo_floor:6', 'none'):
            self.assertIsNotNone(self.check(moving, now=now), now)
        self.assertIsNotNone(self.check(frame(rows=4), now='five_colour'))   # at the limit of a new picture and above: always a stop
        read_step(self.run_dir, with_fill(frame(), 40), icon='five_colour')   # review 126: the same with a DAMAGED bar (`judge` says unsure there, not yes) and an equal icon
        self.assertIsNone(self.check(with_fill(frame(rows=3), 40), now='five_colour'))
        for rows in (4, 6):
            why = self.check(with_fill(frame(rows=rows), 40), now='five_colour')
            self.assertIn('a bar is damaged', why, rows)
            self.assertRegex(why, r'picture share 0\.\d{3}; skill icon `five_colour`, before `five_colour`')
        read_step(self.run_dir, frame(), icon='unknown')
        self.assertIsNotNone(self.check(moving, now='unknown'))          # two unknown icons are no witness
        read_step(self.run_dir, frame(), icon='none')
        self.assertIsNone(self.check(moving, now='none'))                # `none` is a reading: no icon under the CD label on both frames

    def test_between_the_picture_limits_the_bars_must_say_same(self):
        """Review 126 (Low): `judge` gives the code `between` before it looks at the bars. A bar that was damaged on the last judged frame and is full on the capture is the next
        defender of the same kind (or the next bar): an equal icon does not let it pass."""
        read_step(self.run_dir, with_fill(frame(), 40), icon='five_colour')
        self.assertIsNone(self.check(with_fill(frame(rows=3), 40)))      # the same damaged bar behind the turning plates
        self.assertIsNone(self.check(with_fill(frame(rows=3), 25)))      # a hit from outside the tools: the bar fell
        why = self.check(frame(rows=3))
        self.assertIn('HP bar ended: an enemy HP bar is full again', why)
        self.assertIn('wave_changed=unsure sub_wave=ended', why)
        self.assertIn('HP bar unknown: an enemy HP bar rose', self.check(with_fill(frame(rows=3), 70)))
        read_step(self.run_dir, frame('two_a81'), icon='five_colour')
        self.assertIsNone(self.check(frame('two_a40', rows=3)))
        self.assertIn('HP bar unknown', self.check(frame('video_a', rows=3)))   # a bar that cannot be read on the capture
        self.assertIn('HP bar ended', self.check(frame('one_a100', rows=3)))    # the upper bar is gone

    def test_a_known_other_icon_stops_also_with_the_same_picture(self):
        read_step(self.run_dir, frame(), icon='five_colour')
        why = self.check(frame(), now='combo_floor:6')
        self.assertIn('another skill icon', why)
        self.assertIsNone(self.check(frame(), now='unknown'))            # an icon behind an effect on one capture: the bars and the picture decide
        self.assertIsNone(self.check(frame(), now=None))

    def test_bars_that_were_hidden_at_the_read_and_still_are_do_not_stop_every_move(self):
        """arena-1215/b5 wave 3 (a bar under a translucent ring) and b7 wave 4 (a glow): the read step saw no bar. A stop on every capture would have no way on."""
        read_step(self.run_dir, frame(None), icon='disguise')
        self.assertIsNone(self.check(frame(None), now='disguise'))
        self.assertIsNone(self.check(frame(None, rows=2), now='disguise'))   # an idle animation: SAME_SHARE or less
        self.assertIsNone(self.check(frame(None, rows=2), now='unknown'))    # an icon behind an effect on one capture: the picture decides
        self.assertIsNotNone(self.check(frame(None, rows=3), now='unknown'))
        self.assertIsNotNone(self.check(frame(None, rows=6), now='disguise'))
        self.assertIsNotNone(self.check(frame(), now='disguise'))
        self.assertIsNotNone(self.check(frame(None), now='five_colour'))   # no bar and the same picture, but another known icon
        with tempfile.TemporaryDirectory() as tmp:                       # the state of the folder keeps `unsure`: a look with status.py still asks for a read
            wc.update(tmp, frame(None), arena=True, icon='disguise')
            verdict, state = wc.update(tmp, frame(None), arena=True, icon='disguise')
            self.assertEqual((verdict.changed, state['pending_read']), ('unsure', True))

    def test_with_no_bar_on_either_frame_only_the_same_picture_passes(self):
        """Review 126 (Medium), the strict rule. Two different defenders behind the same shield effect (sat-1212/b2 wave 2 and sat-1212/b5 wave 3): no bar is found on either frame, the
        icon label is known and equal, the picture differs by 0.238. With bars an equal icon is the second witness between the limits; with no bar it is the only one, and it is the
        icon of both defenders."""
        read_step(self.run_dir, frame(None), icon='light_cross')
        why = self.check(frame(None, rows=3), now='light_cross')         # between the limits, a known and equal icon: this passed before
        self.assertIn('does not show the enemy of the last judged frame', why)
        self.assertIn(f'no HP bar is found on either frame, so only a picture share of {enemy.SAME_SHARE} or less passes as the same enemy', why)
        self.assertRegex(why, r'picture share 0\.2\d\d; skill icon `light_cross`, before `light_cross`')
        self.assertIn('status.py --capture --run RUN_DIR --defender NAME', wc.capture_line(why))
        read_step(self.run_dir, frame(None, rows=3), icon='light_cross')   # the read step on that capture opens it
        self.assertIsNone(self.check(frame(None, rows=3), now='light_cross'))
        self.assertIsNotNone(self.check(frame(None), now='light_cross'))   # and the first picture is now the other one
        read_step(self.run_dir, frame(), icon='light_cross')              # with a bar on both frames the icon still is the second witness (the plates of sat-1212/b2 wave 1)
        self.assertIsNone(self.check(frame(rows=3), now='light_cross'))

    def test_with_no_bar_a_counter_that_stepped_stops_also_with_the_same_picture(self):
        read_step(self.run_dir, frame(None), icon='light_cross')
        stepped = frame(None)
        stepped[100:135, 0:190] = 230                                    # the chest and coin counter of a stage shows another number: an enemy died
        self.assertIsNone(self.check(frame(None), now='light_cross'))
        self.assertIn('no HP bar is found on either frame and the counter at the top left stepped', self.check(stepped, now='light_cross'))

    def test_nothing_to_compare_is_left_to_the_state(self):
        self.assertIsNone(self.check(frame()))                           # no state: `unread` stops the first wave
        wc.mark_read(self.run_dir, 'replay')                             # a read without a frame (offline replays)
        self.assertIsNone(self.check(frame(rows=6)))
        read_step(self.run_dir, frame(), icon='five_colour')
        wc.battle_over(self.run_dir)
        self.assertIsNone(self.check(frame(rows=6)))
        self.assertIsNotNone(wc.unread(self.run_dir))

    def test_the_gate_of_spin_stops_with_read_defender(self):
        read_step(self.run_dir, frame(arena=True))
        with contextlib.redirect_stdout(io.StringIO()):
            spin_one.capture_gate(self.run_dir, dict(ARENA), frame(arena=True))
            with self.assertRaisesRegex(turn.Stop, r'^read_defender: READ_DEFENDER: the planning capture does not show the enemy of the last judged frame'):
                spin_one.capture_gate(self.run_dir, dict(ARENA), frame('one_c100', art=200, arena=True))
            spin_one.capture_gate(self.run_dir, dict(defender=None, arena=False, use_ignores=False), frame('one_c100', art=200))   # no arena run: the same folder may hold other runs
            seen = dict(defender=None, arena=False, use_ignores=False)
            with self.assertRaisesRegex(turn.Stop, '^read_defender: '):   # the arena is seen on the capture, no option typed
                spin_one.capture_gate(self.run_dir, seen, frame('one_c100', art=200, arena=True))
            self.assertTrue(seen['arena'])

    def test_real_arena_pictures(self):
        """Two recorded defenders (fixtures/wo90/outline): the icon is read from the picture."""
        loki, mufasa = picture('b3w2'), picture('b6w1')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(status.main([str(OUTLINE / 'b6w1.png'), '--run', str(self.run_dir), '--defender', '木法沙']), 0)
        self.assertTrue(wc.icon_known(wc.load_state(self.run_dir)['icon']))
        self.assertIsNone(wc.capture_check(self.run_dir, mufasa))
        self.assertIn('does not show the enemy', wc.capture_check(self.run_dir, loki))


class SpinOnTheFakePhone(unittest.TestCase):
    def run_spin(self, folder, pre, gate=None, post=None, name='x'):
        scene = fake_device.Scene(name, pre=[raw(f) for f in pre], gate=raw(gate) if gate is not None else None, post=raw(post) if post is not None else None)
        dev, solved, real = fake_device.FakeDevice([scene], advance_on_drag=False), [], sp.run

        def watched(cmd, *a, **k):
            if '--spin-frame' in cmd:
                solved.append(cmd)
            return real(cmd, *a, **k)
        with dev.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), patch.object(sp, 'run', watched):
            try:
                code = spin_one.run(Path(folder), name, ['--search-ms=0', '--search-states=20000', '--first-combos=2+'])
            except (turn.Stop, ValueError) as error:
                code = str(error)
        return code, [e for d in dev.drags for e in d.events], solved

    def test_a_wave_that_ended_outside_the_tools_stops_before_the_solver_and_before_any_touch(self):
        first, second = frame(arena=True), frame('one_c100', art=200, arena=True)
        with tempfile.TemporaryDirectory() as tmp:
            read_step(tmp, first)                                        # the operator read the first defender; the kill was sent with a typed plan through drag.py
            code, touches, solved = self.run_spin(tmp, [second], second, second)
            self.assertTrue(str(code).startswith('read_defender: READ_DEFENDER: the planning capture does not show the enemy'), code)
            self.assertIn('status.py --capture --run RUN_DIR --defender NAME', code)
            self.assertEqual((touches, solved), ([], []))
            read_step(tmp, second)
            after = second.copy()
            after[620:1070] = after[620:1070, ::-1]
            code, touches, solved = self.run_spin(tmp, [second], second, after, name='y')
            self.assertEqual((code, len(solved)), (0, 1))
            self.assertTrue(touches)


class DragAndThePrompt(unittest.TestCase):
    """Issue #13, the open hole of review 118: `drag.py RUN REF PLAN` with a typed plan sent on an open selection prompt."""
    PLAN = 'path=0,4 1,4 2,4 2,3\n'

    def typed(self, reference, live, post=None):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / 'ref.raw').write_bytes(raw(reference))
            (run / 'typed.plan').write_text(self.PLAN, encoding='utf-8')
            scene = fake_device.Scene('x', pre=[raw(reference)], gate=raw(live), post=raw(post) if post is not None else None)
            dev = fake_device.FakeDevice([scene], advance_on_drag=False)
            with dev.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = drag.main([str(run), str(run / 'ref.raw'), str(run / 'typed.plan')])
            return code, [e for d in dev.drags for e in d.events], (run / 'actions.log').read_text(encoding='utf-8'), dev.served

    def test_a_typed_plan_on_an_open_prompt_is_refused_with_the_reason_of_order_118(self):
        for name in ('gods-night/sd1.png', 'phone-heart/s5.png', 'sat-1212/352-before.png'):
            prompt = fx.paint(frame(), name)
            with patch.object(drag.special_cells, 'PreTouch', side_effect=AssertionError('no reader runs on a prompt')):
                code, touches, log, served = self.typed(prompt, prompt)
            self.assertEqual((code, touches, served), (1, [], []), name)   # before any capture
            self.assertIn('exit=1 | Refused before touch. GuardRefusal: selection_prompt: the game waits for the choice of a skill', log)

    def test_a_board_that_may_be_a_prompt_is_refused_too(self):
        maybe, opened = frame(), fx.paint(frame())
        for i, (x, y) in enumerate(fx.points()):
            if i < 11:
                maybe[y - 9:y + 10, x - 9:x + 10] = opened[y - 9:y + 10, x - 9:x + 10]
        code, touches, log, _ = self.typed(maybe, maybe)
        self.assertEqual((code, touches), (1, []))
        self.assertIn('GuardRefusal: selection_prompt_maybe: ', log)

    def test_a_prompt_that_opened_after_the_reference_is_refused_on_the_capture_before_the_touch(self):
        code, touches, log, served = self.typed(frame(), fx.paint(frame()))
        self.assertEqual((code, touches), (1, []))
        self.assertIn(('gate', 'x'), served)
        self.assertIn('GuardRefusal: selection_prompt: ', log)           # the prompt is named, not `Board comparison refused`
        with self.assertRaisesRegex(drag.GuardRefusal, '^selection_prompt: '):
            drag.no_selection_prompt(fx.paint(frame()))
        self.assertIsNone(drag.no_selection_prompt(frame()))
        source = (HERE / 'drag.py').read_text(encoding='utf-8')
        send = source[source.index('def send_once('):source.index('def main(args):')]
        self.assertLess(send.index('no_selection_prompt(frame)'), send.index('compare_boards(reference, before'))

    def test_a_prompt_on_another_board_than_the_reference_is_named_as_a_prompt(self):
        """Review 126 (Low): the prompt check runs BEFORE the board comparison. A hand that moved the board and opened a prompt must not read `Board comparison refused` (the operator would
        capture again and plan on the prompt)."""
        moved = frame()
        moved[620:1070] = moved[620:1070, ::-1]
        self.assertTrue(drag.compare_boards(drag.board(frame()), drag.board(moved))[0])   # the comparison alone refuses this capture
        code, touches, log, served = self.typed(frame(), fx.paint(moved))
        self.assertEqual((code, touches), (1, []))
        self.assertIn(('gate', 'x'), served)
        self.assertIn('GuardRefusal: selection_prompt: ', log)
        self.assertNotIn('Board comparison refused', log)

    def test_a_reference_file_that_cannot_be_read_is_left_to_the_reader_and_the_capture_is_still_checked(self):
        """Callers with their own reader (tests, replays) pass a reference that is no file: the prompt check of the reference does not refuse for the file, the reader below does."""
        from unittest.mock import Mock
        prompt = fx.paint(frame())
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / 'typed.plan').write_text(self.PLAN, encoding='utf-8')
            dev = fake_device.FakeDevice([fake_device.Scene('x', pre=[raw(prompt)], gate=raw(prompt), post=None)], advance_on_drag=False)
            with dev.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), \
                    patch.object(drag.special_cells, 'PreTouch', return_value=Mock(notes=[])):
                code = drag.execute_plan(drag.adb_command(), run, run / 'no-such-file.raw', run / 'typed.plan', drag.route(self.PLAN), drag.board(prompt))
            log = (run / 'actions.log').read_text(encoding='utf-8')
        self.assertEqual((code, [e for d in dev.drags for e in d.events]), (1, []))
        self.assertIn('GuardRefusal: selection_prompt: ', log)   # from the capture before the touch

    def test_a_typed_plan_on_an_ordinary_board_is_sent_as_before(self):
        after = frame()
        after[620:1070] = after[620:1070, ::-1]
        code, touches, log, _ = self.typed(frame(), frame(), after)
        self.assertEqual(code, 0, log)
        self.assertTrue(touches)

    def test_a_reference_as_a_png_is_read_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ref.png'
            cv2.imwrite(str(path), fx.paint(frame()))
            with self.assertRaisesRegex(drag.GuardRefusal, '^selection_prompt: '):
                drag.no_selection_prompt(drag.reference_frame(path))
            (Path(tmp) / 'bad.png').write_bytes(b'no picture')
            with self.assertRaises(ValueError):
                drag.reference_frame(Path(tmp) / 'bad.png')


class DragMarksItsMove(unittest.TestCase):
    """Issue #83: a typed plan can end the wave as a move of spin.sh can. Without a mark in the run folder a second EQUAL defender (the same bars, picture and icon) got the next move of spin.sh unread."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name)

    def typed(self, live, post):
        """(exit code, was the board touched, the printed text) of `drag.py RUN REF PLAN` on the plain arena board."""
        reference = frame(arena=True)
        (self.run_dir / 'ref.raw').write_bytes(raw(reference))
        (self.run_dir / 'typed.plan').write_text(DragAndThePrompt.PLAN, encoding='utf-8')
        dev, out = fake_device.FakeDevice([fake_device.Scene('x', pre=[raw(reference)], gate=raw(live), post=raw(post))], advance_on_drag=False), io.StringIO()
        with dev.installed(), fake_device.environment('FAKE0001'), patch.object(turn, 'scan', return_value=dict(BATTLE)), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):   # (no text is read with OCR: no change seen, and a battle screen)
            code = drag.main([str(self.run_dir), str(self.run_dir / 'ref.raw'), str(self.run_dir / 'typed.plan')])
        return code, any(d.events for d in dev.drags), out.getvalue()

    def test_the_next_move_of_spin_waits_until_the_screen_after_the_typed_plan_is_judged(self):
        first = frame(arena=True)
        after = first.copy()
        after[620:1070] = after[620:1070, ::-1]
        for post, want in ((after, 0), (first, 3)):   # played; no change seen, the outcome is open
            read_step(self.run_dir, first)
            self.assertIsNone(wc.unread(self.run_dir))
            code, touched, text = self.typed(first, post)
            self.assertEqual((code, touched), (want, True), text)
            self.assertIn('WAVE_STATE this move is open in the run folder', text)
            self.assertIn('a move was sent and no frame after it was judged', wc.unread(self.run_dir))
            code, touches, solved = SpinOnTheFakePhone().run_spin(self.run_dir, [after], after, after, name=f'next{want}')   # the same bars, picture and icon: the capture alone says nothing
            self.assertTrue(str(code).startswith('read_defender: '), code)
            self.assertEqual((touches, solved), ([], []))
        with patch.object(wc, 'icon_of', return_value='none'):
            wc.update(self.run_dir, with_fill(after, 60), before=first, arena=True)   # `status.py --capture --run RUN --ref REF`: the same enemy, damaged
        self.assertIsNone(wc.unread(self.run_dir))

    def test_a_refused_plan_leaves_the_state_as_it_was(self):
        first, prompt = frame(arena=True), fx.paint(frame(arena=True))
        read_step(self.run_dir, first)
        for before in ('nothing is open', 'a move is open'):
            state = wc.load_state(self.run_dir)
            code, touched, text = self.typed(prompt, first)
            self.assertEqual((code, touched, 'WAVE_STATE' in text), (1, False, False), text)
            self.assertEqual(wc.load_state(self.run_dir), state, before)
            wc.mark_touch(self.run_dir)   # an earlier move with exit 3: a refused plan does not close it

    def test_a_folder_without_a_state_gets_none(self):
        after = frame(arena=True)
        after[620:1070] = after[620:1070, ::-1]
        code, touched, text = self.typed(frame(arena=True), after)
        self.assertEqual((code, touched, 'WAVE_STATE' in text, wc.load_state(self.run_dir)), (0, True, False, None))


class EndReason(unittest.TestCase):
    """drag.end_reason (the evidence after an uncertain release) reads the ONE wave signal."""

    def reason(self, before, after):
        with patch.object(turn, 'scan', return_value=dict(BATTLE)):
            return drag.end_reason(raw(before), raw(after), reader=object())

    def test_a_new_line_up_is_evidence_and_a_damaged_two_bar_enemy_is_not(self):
        self.assertEqual(self.reason(frame('one_a100', art=20), frame('one_c100', art=200)), 'a new enemy line-up after the release (new wave)')
        before, after = frame('two_a81', art=20), frame('two_a40', art=200)
        self.assertEqual(enemy.changed(before, after), 'new')            # what end_reason read before: the lower bar alone
        self.assertIsNone(self.reason(before, after))
        self.assertIsNone(self.reason(frame(), with_fill(frame(), 40)))
        self.assertNotIn('enemy.changed(', (HERE / 'drag.py').read_text(encoding='utf-8').split('def end_reason(')[1].split('def dissolve_reason(')[0].split('"""')[2])


class NextDefenderOfTurn(unittest.TestCase):
    """turn.arena_next_wave after a banner: a frame with another enemy picture is the next defender only when no bar of it is readable and damaged, the upper bar too (turn.damaged_bar)."""

    def next_wave(self, upper):
        """The answer for a frame after a banner whose enemy has a full lower bar and the upper bar UPPER, with another picture than the reference."""
        ref, now = frame(), frame(art=200)
        a = type('A', (), {})()
        a.stage, a.wave = dict(kind='arena', waves=[1, 2, 3]), 1
        data = dict(hp=(1, 1), dialog=[], warnings=[], transition=False, result=False)
        stack = lambda f: [(100, 440, 100, None if f is ref else upper)]   # noqa: E731
        with patch.object(enemy, 'hp_bars', return_value=[(100, 440, 100)]), patch.object(enemy, 'hp_stack', side_effect=stack), \
                patch.object(turn, 'arena_panel_unchanged', side_effect=lambda name, *_: name == 'party'):
            return turn.arena_next_wave(a, ref, now, data, (1, 1), banner=True), wc.judge_frames(ref, now, arena=True)

    def test_a_damaged_upper_bar_is_never_the_next_defender(self):
        """Review 126 (Low): the lower bar of a two-bar enemy is full all the time, so the old test of the lower bars alone let this frame count as the next defender."""
        went, verdict = self.next_wave(40)
        self.assertEqual((verdict.changed, verdict.code), ('unsure', 'picture'))   # the signal alone opens the banner rule
        self.assertIsNone(went)
        self.assertTrue(turn.damaged_bar(frame('two_a40')))
        self.assertFalse(turn.damaged_bar(frame('two_b100')))
        self.assertFalse(turn.damaged_bar(frame('video_a')))            # a bar that is not readable is not damaged
        self.assertFalse(turn.damaged_bar(frame(None)))

    def test_the_banner_rule_still_opens_for_a_full_and_for_an_unreadable_bar(self):
        self.assertEqual(self.next_wave(100)[0], 2)                      # every bar full: `yes`
        went, verdict = self.next_wave('?')                              # work order 68: the next defender behind a glow, after its banner
        self.assertEqual((verdict.changed, went), ('unsure', 2))


@unittest.skipUnless((replay_session.data_root() / 'arena-1215' / 'b1' / 'w4a.ref.raw').is_file(), 'needs the recordings of the main folder')
class Recorded(unittest.TestCase):
    """The 11 recorded wave changes that passed without a read (review 118): the move before was refused and the wave was ended outside spin.sh."""
    CASES = [('arena-1215/b1', 'w3a', 'w4a'), ('arena-1215/b3', 'w2a', 'w3a'), ('arena-1215/b4', 'w2a', 'w3a'), *((f'arena-1215/b{i}', 'w1a', 'w2a') for i in range(6, 11)),
             ('arena-1216/b1', 'w4', 'w5'), ('arena-1216/b2', 'w4', 'w5'), ('arena-1217/b1', 'w1', 'w2')]

    def frames(self, battle, read, capture):
        folder = replay_session.data_root() / battle
        return replay126.frame_of(folder / f'{read}.ref.raw'), replay126.frame_of(folder / f'{capture}.ref.raw')

    def test_each_of_the_eleven_stops_with_read_defender_and_goes_on_after_the_read(self):
        for battle, read, capture in self.CASES:
            with self.subTest(battle), tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
                first, second = self.frames(battle, read, capture)
                read_step(tmp, first)                                    # the read of the wave before, on the planning capture of the move that was refused
                arena = dict(defender=None, arena=False, use_ignores=False)
                spin_one.read_pending(tmp, arena)                        # the state file alone lets the move pass: that was the gap
                spin_one.capture_gate(tmp, arena, first)
                with self.assertRaisesRegex(turn.Stop, '^read_defender: READ_DEFENDER: the planning capture'):
                    spin_one.capture_gate(tmp, dict(defender=None, arena=False, use_ignores=False), second)
                read_step(tmp, second)
                spin_one.capture_gate(tmp, dict(defender=None, arena=False, use_ignores=False), second)

    def test_the_real_spin_stops_on_one_of_them_before_the_solver(self):
        first, second = self.frames(*self.CASES[0])
        with tempfile.TemporaryDirectory() as tmp:
            read_step(tmp, first)
            code, touches, solved = SpinOnTheFakePhone().run_spin(tmp, [second], second, second)
        self.assertTrue(str(code).startswith('read_defender: '), code)
        self.assertEqual((touches, solved), ([], []))

    def test_two_captures_of_one_still_screen_pass(self):
        """A planning capture and the capture before the touch of the same move: the plates of sat-1212/b2 turn (0.24 of the picture), the icon is the second witness."""
        for battle, name in (('sat-1212/b2', 'w1m2'), ('arena-1215/b3', 'w5a'), ('arena-1215/b1', 'w1a')):
            folder = replay_session.data_root() / battle
            turn_ = next(t for t in replay_session.parse_actions(folder) if t.name == name)
            with self.subTest(battle), tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
                read_step(tmp, replay126.frame_of(folder / turn_.ref))
                spin_one.capture_gate(tmp, dict(defender=None, arena=False, use_ignores=False), replay126.frame_of(folder / turn_.gate['id']))

    def test_two_defenders_behind_the_same_shield_effect_stop(self):
        """Review 126 (Medium): sat-1212/b2 wave 2 and sat-1212/b5 wave 3 are two different enemies behind the yellow light-cross shield. No HP bar is found on either frame, the icon
        label is `light_cross` on both, the picture differs by 0.238: the pair passed the capture check in both directions. The same defender on two captures still goes on."""
        root = replay_session.data_root()
        one, other = replay126.frame_of(root / 'sat-1212/b2/w2m2.ref.raw'), replay126.frame_of(root / 'sat-1212/b5/w3m1.ref.raw')
        self.assertEqual((enemy.hp_stack(one), enemy.hp_stack(other)), ([], []))
        self.assertEqual((wc.icon_of(one), wc.icon_of(other)), ('light_cross', 'light_cross'))
        for read, capture in ((one, other), (other, one)):
            with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
                read_step(tmp, read)
                spin_one.capture_gate(tmp, dict(defender=None, arena=False, use_ignores=False), read)   # the defender that was read goes on
                with self.assertRaisesRegex(turn.Stop, r'^read_defender: READ_DEFENDER: the planning capture does not show the enemy .*no HP bar is found on either frame.*picture share 0\.2\d\d'):
                    spin_one.capture_gate(tmp, dict(defender=None, arena=False, use_ignores=False), capture)
                read_step(tmp, capture)                                  # the read step opens it
                spin_one.capture_gate(tmp, dict(defender=None, arena=False, use_ignores=False), capture)
        folder = root / 'sat-1212/b2'
        turn_ = next(t for t in replay_session.parse_actions(folder) if t.name == 'w2m2')   # two captures of this defender on one still screen
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            read_step(tmp, one)
            spin_one.capture_gate(tmp, dict(defender=None, arena=False, use_ignores=False), replay126.frame_of(folder / turn_.gate['id']))

    def test_the_recorded_two_bar_boss(self):
        """preset-run/s4/b: the upper bar falls over nine moves and is gone after r4; diva/hl q02 to q03: the same damaged boss behind an effect was called a new wave."""
        root = replay_session.data_root()
        f = lambda name: replay126.frame_of(root / name)   # noqa: E731
        fell = judge(f('preset-run/s4/b/q2.ref.raw'), f('preset-run/s4/b/q2.png'))
        self.assertEqual((fell.changed, fell.sub_wave), ('no', 'same'))
        ended = judge(f('preset-run/s4/b/drag-gate-1797173460146105100.raw'), f('preset-run/s4/b/drag-gate-1797173460146105100.post.raw'))
        self.assertEqual((ended.changed, ended.sub_wave, ended.bar_changed), ('no', 'ended', True))
        effect = judge(f('diva/hl/q02.png'), f('diva/hl/q03.png'))
        self.assertEqual(effect.changed, 'unsure')
        self.assertEqual(enemy.changed(f('diva/hl/q02.png'), f('diva/hl/q03.png')), 'new')


if __name__ == '__main__':
    unittest.main()
