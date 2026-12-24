"""Work order 90, item 2: the wave-change signal (wave_change.py) on recorded frames of the arena (arena-1215) and of a stage with several bars (gods-night/b). No device.

The fingerprints in fixtures/wo90/wave/fingerprints.json were made from the recorded frames by make_wo90_fixtures.py (the source of each is named in the file); four crops of the
enemy panel test the reader of the frame itself."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

import ocr_cache
import spin_one
import status
import turn
import wave_change as wc

ocr_cache.install()
HERE = Path(__file__).resolve().parent
FX = HERE / 'fixtures' / 'wo90'
PRINTS = json.loads((FX / 'wave' / 'fingerprints.json').read_text(encoding='utf-8'))


def verdict(a, b, banner=False):
    return wc.judge(PRINTS[a]['fingerprint'], PRINTS[b]['fingerprint'], banner)


def crop_frame(label):
    out = np.full((1170, 540, 3), 45, np.uint8)
    out[100:470] = cv2.imread(str(FX / 'wave' / f'{label}.png'))
    return out


# (before, after, what the run says: the wave changed (yes), did not (no), or only the bar (bar)); the frames are those of the moves of 2026-12-15
ARENA = [('a-b3w1', 'a-b3w2', 'yes'), ('a-b3w2', 'a-b3w3', 'yes'), ('a-b3w3', 'a-b3w4', 'yes'), ('a-b3w4', 'a-b3w5', 'yes'), ('a-b6w1', 'a-b6w2', 'yes'),
         ('a-b6w5a', 'a-b6w5b', 'no'), ('a-b8w5a', 'a-b8w5b', 'no'), ('a-b8w5b', 'a-b8w5c', 'no'), ('a-b5w1e', 'a-b5w2a', 'yes'), ('a-b5w2a', 'a-b5w2b', 'no'),
         ('a-b5w2b', 'a-b5w2c', 'yes'), ('a-b5w2c', 'a-b5w2d', 'no'), ('a-b7w4a', 'a-b7w4p', 'no')]
GODS = [('g-m31', 'g-m33', 'yes'), ('g-m33', 'g-m34', 'yes'), ('g-m34', 'g-m36', 'bar'), ('g-m36', 'g-m37', 'yes'), ('g-m39', 'g-m40', 'bar'), ('g-m40', 'g-m41', 'yes'),
        ('g-m41', 'g-m42', 'yes'), ('g-m42', 'g-m43', 'yes')]


class RecordedPairs(unittest.TestCase):
    def test_a_missed_change_is_never_no(self):
        """The dangerous error: a pair of different waves judged `no`. Every pair that the run labelled as a change is yes or unsure."""
        for a, b, said in ARENA + GODS:
            v = verdict(a, b)
            if said == 'yes':
                self.assertIn(v.changed, ('yes', 'unsure'), (a, b, v))
        # the incident of battle 5: the move that killed wave 2 and the move on wave 3 that nobody read
        self.assertEqual(verdict('a-b5w2b', 'a-b5w2c').changed, 'unsure')

    def test_no_only_for_the_same_enemy(self):
        for a, b, said in ARENA + GODS:
            v = verdict(a, b)
            if v.changed == 'no':
                self.assertIn(said, ('no', 'bar'), (a, b, v))

    def test_the_clean_cases_are_decided(self):
        for pair, expected in ((('a-b3w1', 'a-b3w2'), 'yes'), (('a-b3w3', 'a-b3w4'), 'yes'), (('a-b5w1e', 'a-b5w2a'), 'yes'), (('a-b6w5a', 'a-b6w5b'), 'no'),
                               (('a-b8w5a', 'a-b8w5b'), 'no'), (('a-b5w2a', 'a-b5w2b'), 'no'), (('g-m31', 'g-m33'), 'yes'), (('g-m36', 'g-m37'), 'yes'), (('g-m39', 'g-m40'), 'no')):
            self.assertEqual(verdict(*pair).changed, expected, pair)

    def test_a_second_bar_of_the_same_stage_enemy_is_not_called_a_new_wave(self):
        self.assertNotEqual(verdict('g-m34', 'g-m36').changed, 'yes')   # wave 3 bar 1 to bar 2: the same enemy (the idle picture moved by 0.15)

    def test_unreadable_bars_are_unsure_never_no(self):
        for a, b in (('a-b7w4a', 'a-b7w4p'), ('a-b5w2c', 'a-b5w2d')):
            self.assertEqual(verdict(a, b).changed, 'unsure', (a, b))


class Rules(unittest.TestCase):
    def fp(self, bars, art=0, counter=0):
        return dict(bars=[list(b) for b in bars], art=art if isinstance(art, list) else np.full((14, 27, 3), art).tolist(), counter=np.full((9, 48), counter).tolist())

    def test_the_same_places_full_bars_and_another_picture_is_a_new_wave(self):
        self.assertEqual(wc.judge(self.fp([(100, 440, 100)], 20), self.fp([(100, 440, 100)], 200)).changed, 'yes')

    def test_a_damaged_bar_with_another_picture_is_unsure(self):
        self.assertEqual(wc.judge(self.fp([(100, 440, 100)], 20), self.fp([(100, 440, 60)], 200)).changed, 'unsure')

    def test_the_same_picture_is_no_and_a_refilled_bar_is_a_bar_change(self):
        v = wc.judge(self.fp([(100, 440, 100)], 20), self.fp([(100, 440, 100)], 22))
        self.assertEqual((v.changed, v.bar_changed), ('no', False))
        v = wc.judge(self.fp([(100, 440, 10)], 20), self.fp([(100, 440, 100)], 20))   # a bar that was at 10 percent is full again and the enemy is the same
        self.assertEqual((v.changed, v.bar_changed, v.text()), ('no', True, 'wave_changed=no bar_changed=yes sub_wave=ended'))   # work order 126: the HP-bar answer is on the same line
        v = wc.judge(self.fp([(100, 440, 10)], 20), self.fp([(100, 440, 100)], 200))   # ... with another picture it is a new wave
        self.assertEqual((v.changed, v.bar_changed), ('yes', False))

    def test_fewer_bars_need_a_damaged_survivor_to_be_no(self):
        before = self.fp([(75, 130, 100), (200, 250, 100), (300, 350, 100)], 20)
        self.assertEqual(wc.judge(before, self.fp([(75, 130, 100), (200, 250, 40)], 20)).changed, 'no')
        self.assertEqual(wc.judge(before, self.fp([(75, 130, 100)], 20)).changed, 'unsure')   # a new wave with fewer enemies looks like this

    def test_more_bars_or_a_new_place_is_yes_only_when_full(self):
        one = self.fp([(100, 440, 100)], 20)
        self.assertEqual(wc.judge(one, self.fp([(75, 130, 100), (200, 250, 100)], 20)).changed, 'yes')
        self.assertEqual(wc.judge(one, self.fp([(75, 130, 100), (200, 250, 70)], 20)).changed, 'unsure')
        self.assertEqual(wc.judge(one, self.fp([(100, 440, 100), (460, 500, 100)], 20)).changed, 'yes')

    def test_the_counter_and_the_banner_never_leave_a_no(self):
        a = self.fp([(100, 440, 100)], 20, counter=10)
        self.assertEqual(wc.judge(a, self.fp([(100, 440, 100)], 20, counter=200)).changed, 'unsure')
        self.assertEqual(wc.judge(a, self.fp([(100, 440, 100)], 20, counter=10), banner=True).changed, 'unsure')
        self.assertEqual(wc.judge(None, a).changed, 'unsure')

    def test_a_picture_between_the_limits_is_unsure(self):
        art = np.full((14, 27, 3), 20)
        art[:, :5] = 200   # 5 of 27 columns: 0.185 of the cells
        self.assertEqual(wc.judge(self.fp([(100, 440, 100)], 20), self.fp([(100, 440, 100)], art.tolist())).changed, 'unsure')


class Fingerprint(unittest.TestCase):
    def test_the_fingerprint_of_a_crop_is_the_fingerprint_of_the_recorded_frame(self):
        """The crop of the enemy panel (rows 100 to 470) carries every signal that the fingerprint uses."""
        for label in ('a-b3w1', 'a-b3w2', 'a-b6w5a', 'a-b6w5b'):
            self.assertEqual(wc.fingerprint(crop_frame(label)), PRINTS[label]['fingerprint'], label)

    def test_judge_frames_on_the_crops(self):
        self.assertEqual(wc.judge_frames(crop_frame('a-b3w1'), crop_frame('a-b3w2')).changed, 'yes')
        self.assertEqual(wc.judge_frames(crop_frame('a-b6w5a'), crop_frame('a-b6w5b')).changed, 'no')


class RunState(unittest.TestCase):
    def test_the_counter_the_pending_read_and_the_acknowledgement(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = wc.update(tmp, crop_frame('a-b3w1'))
            self.assertEqual((first[0].changed, first[1]['wave_seen'], first[1]['pending_read']), ('no', 1, False))
            v, state = wc.update(tmp, crop_frame('a-b3w2'))
            self.assertEqual((v.changed, state['wave_seen'], state['pending_read']), ('yes', 2, True))
            v, state = wc.update(tmp, crop_frame('a-b3w2'))   # the same wave again: no, but the read is still pending
            self.assertEqual((v.changed, state['wave_seen'], state['pending_read']), ('no', 2, True))
            self.assertIsNotNone(wc.pending(tmp))
            wc.acknowledge(tmp, '洛基')
            self.assertIsNone(wc.pending(tmp))
            self.assertEqual(wc.load_state(tmp)['defender'], '洛基')
            v, state = wc.update(tmp, crop_frame('a-b6w5a'))
            self.assertEqual((v.changed, state['wave_seen']), ('yes', 3))

    def test_the_move_reference_frame_is_the_state_before_the_move(self):
        with tempfile.TemporaryDirectory() as tmp:
            v, state = wc.update(tmp, crop_frame('a-b3w2'), before=crop_frame('a-b3w1'))
            self.assertEqual((v.changed, state['wave_seen']), ('yes', 2))

    def test_a_damaged_state_file_starts_a_new_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, wc.STATE).write_text('{not json', encoding='utf-8')
            self.assertIsNone(wc.load_state(tmp))
            self.assertEqual(wc.update(tmp, crop_frame('a-b3w1'))[1]['wave_seen'], 1)

    def test_read_lines_name_the_way_on(self):
        v, state = wc.Verdict('yes', 'x'), dict(wave_seen=3)
        text = ' '.join(wc.read_lines(v, state))
        self.assertIn('wave_changed=yes wave_seen=3', text)
        self.assertIn('READ_DEFENDER', text)
        self.assertIn('--defender', text)
        self.assertEqual(wc.read_lines(wc.Verdict('no', 'x'), state), [])


class StatusLine(unittest.TestCase):
    def run_status(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = status.main([str(a) for a in args])
        return code, out.getvalue().splitlines()

    def test_status_prints_wave_changed_and_the_state_survives_between_calls(self):
        a, b = FX / 'outline' / 'b3w2.png', FX / 'outline' / 'b6w1.png'
        with tempfile.TemporaryDirectory() as tmp:
            code, lines = self.run_status(a, '--run', tmp)
            self.assertIn(' wave_changed=no wave_seen=1', lines[-1])
            code, lines = self.run_status(b, '--run', tmp)   # another defender on the next frame
            self.assertTrue(lines[-1].startswith('STATUS ') and ' wave_changed=yes wave_seen=2' in lines[-1], lines[-1])
            self.assertLess(lines[-1].index('wave_changed='), lines[-1].index('defender='), lines[-1])   # the defender fields stay last (older readers of the line)
            self.assertTrue(lines[0].startswith('WAVE_CHANGED wave_changed=yes wave_seen=2'), lines)
            self.assertTrue(any(l.startswith('READ_DEFENDER') for l in lines))
            self.assertEqual(sum(l.startswith('STATUS ') for l in lines), 1)
            self.assertIsNotNone(wc.pending(tmp))
            # the operator names the defender of THIS screen: no READ_DEFENDER, the read is cleared, the entry is printed
            code, lines = self.run_status(b, '--run', tmp, '--defender', '木法沙')
            self.assertFalse(any(l.startswith(('READ_DEFENDER', 'WAVE_CHANGED')) for l in lines), lines)
            self.assertTrue(lines[0].startswith('DEFENDER_LIST shape-strict'), lines[0])
            self.assertIsNone(wc.pending(tmp))

    def test_a_wrong_name_leaves_the_state_alone(self):
        b = FX / 'outline' / 'b6w1.png'
        with tempfile.TemporaryDirectory() as tmp:
            wc.save_state(tmp, dict(wave_seen=2, pending_read=True, defender=None, fp=None, last='x'))
            with contextlib.redirect_stderr(io.StringIO()):
                code, _ = self.run_status(b, '--run', tmp, '--defender', '潔琪')
            self.assertEqual(code, 2)
            self.assertIsNotNone(wc.pending(tmp))

    def test_without_run_and_without_a_reference_the_signal_is_unsure(self):
        """Work order 118: one wave signal on every line; nothing to compare with is `unsure`, never `no`."""
        code, lines = self.run_status(FX / 'outline' / 'b3w2.png')
        self.assertTrue(lines[-1].startswith('STATUS wave_changed=unsure hp='), lines[-1])
        self.assertNotIn('wave_seen', lines[-1])
        code, lines = self.run_status(FX / 'outline' / 'b3w2.png', '--ref', FX / 'outline' / 'b3w2.png')
        self.assertTrue(lines[-1].startswith('STATUS wave_changed=no hp='), lines[-1])


class SpinGate(unittest.TestCase):
    def test_a_pending_read_stops_the_next_arena_move_before_any_device_access(self):
        with tempfile.TemporaryDirectory() as tmp:
            wc.save_state(tmp, dict(wave_seen=2, pending_read=True, defender=None, fp=None, last='wave_changed=yes the same bar places'))
            arena = dict(defender=None, arena=True, use_ignores=False)
            with self.assertRaisesRegex(turn.Stop, 'read_defender: .*READ_DEFENDER'):
                spin_one.read_pending(Path(tmp), arena)
            self.assertIsNotNone(wc.pending(tmp))
            with self.assertRaisesRegex(turn.Stop, 'read_defender'):
                spin_one.read_pending(Path(tmp), dict(arena, defender='unlisted'))   # review 90 round 1: a --defender on the move never clears it
            self.assertIsNotNone(wc.pending(tmp))
            wc.acknowledge(tmp, 'unlisted')   # the separate read step (status.py --run DIR --defender NAME)
            spin_one.read_pending(Path(tmp), arena)

    def test_a_run_that_is_no_arena_run_is_not_stopped(self):
        with tempfile.TemporaryDirectory() as tmp:
            wc.save_state(tmp, dict(wave_seen=2, pending_read=True, defender=None, fp=None, last=''))
            spin_one.read_pending(Path(tmp), dict(defender=None, arena=False, use_ignores=False))
            self.assertIsNotNone(wc.pending(tmp))

    def test_spin_sh_gives_status_the_run_folder(self):
        text = (HERE / 'spin.sh').read_text(encoding='utf-8')
        self.assertIn('--run "$d"', text)


if __name__ == '__main__':
    unittest.main()
