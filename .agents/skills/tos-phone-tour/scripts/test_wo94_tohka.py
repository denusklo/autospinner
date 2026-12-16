"""Work order 94, item 1 (issue #17): the reader of 十香's charge (slot 6) in taps.py.

Fixtures: fixtures/wo94/tohka/ are crops (100x120 pixels of the 540x1170 frame, the portrait of slot 6 and the band above it) of recorded frames of 2026-12-15 and 2026-12-16
(gods-night, main folder), with the look that the operator's log and the launch history give them (labels.json). Her three looks: plain (under 100), red-orange (the aura of 四糸乃,
100 to about 200), pink-purple (about 200 and more). The old reader looked for red only.
Also (skipped when the main folder frames are not there): the 24 reference frames of runs 4 to 7 and m384 to m386 against the launch history. No sweep of the whole folder (the measure over 394 frames is in the report).
NOT proven here: a live move with the new reader; the dialog of 十香 is the sure source for 最後之劍 (the pictures do not show it).
"""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import status
import taps

def main_shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'gods-night' / 'b').is_dir()), None)


SHOTS = main_shots()
FIX = HERE / 'fixtures' / 'wo94' / 'tohka'
LABELS = json.loads((FIX / 'labels.json').read_text(encoding='utf8'))


def embed(name):
    """The crop on a black 540x1170 frame at its place (x 440, y 480)."""
    crop = cv2.imread(str(FIX / f'{name}.png'))
    frame = np.zeros((1170, 540, 3), np.uint8)
    frame[480:600, 440:540] = crop
    return frame


class Looks(unittest.TestCase):
    def test_every_fixture_reads_as_its_look(self):
        for name, look in LABELS.items():
            with self.subTest(name=name):
                want = 'not_charged' if look == 'not_charged' else 'charged'
                self.assertEqual(taps.tohka_state(embed(name)), want)

    def test_the_purple_look_is_not_a_red_glow(self):
        """The old red-only share read the purple look as dark: that was the gap of runs 4 to 7 (m159, m178, m218)."""
        for name, look in LABELS.items():
            if look == 'charged_purple':
                with self.subTest(name=name):
                    self.assertLess(taps.glow_shares(embed(name))[6], taps.GLOW_MIN)
                    self.assertEqual(taps.glowing_slots(embed(name), (6,)), [6])

    def test_the_red_look_of_m385_is_charged_and_the_report_says_so(self):
        """m385 (共鳴 BOSS): the picture said charged before the move (red) and after it (purple: the launch did not reset her). Slot 2 did nothing either: the cause is not the reader.
        'charged' means 100 or more hearts, not 'the launch will land'."""
        self.assertEqual(taps.tohka_state(embed('charged_red-m385-ref')), 'charged')
        self.assertEqual(taps.tohka_state(embed('charged_purple-m385-after')), 'charged')
        self.assertEqual(taps.launch_result([6], embed('charged_purple-m385-after')), {'launched': 0, 'planned': 1, 'still_charged': [6], 'charged_now': [6]})

    def test_a_dark_or_blank_frame_is_unknown_never_not_charged(self):
        self.assertEqual(taps.tohka_state(embed('blank-m214-after')), 'unknown')
        self.assertEqual(taps.tohka_state(np.zeros((1170, 540, 3), np.uint8)), 'unknown')
        self.assertEqual(taps.tohka_state(np.zeros((10, 10, 3), np.uint8)), 'unknown')   # not a battle frame: no exception

    def test_a_row_dimmed_by_a_dialog_is_unknown(self):
        """The gear menu dims the row: 5 of 60 recorded dialog frames read not_charged before the brightness limit (rc-m154a: a plain-looking dimmed portrait)."""
        self.assertEqual(taps.tohka_state(embed('dialog-m154a')), 'unknown')
        self.assertLess(taps.tohka_shares(embed('dialog-m154a'))['bright'], taps.TOHKA_MIN_BRIGHT)
        for name in LABELS:
            self.assertGreaterEqual(taps.tohka_shares(embed(name))['bright'], 130, name)   # no battle fixture is near the limit
            dimmed = (embed(name) * 0.3).astype(np.uint8)
            self.assertEqual(taps.tohka_state(dimmed), 'unknown', name)

    def test_an_info_popup_over_the_row_is_unknown(self):
        """Review 94 Low: b/m81.ref.png, an enemy info popup covers most of the portrait (brightness 101). With the limit at 100 it read not_charged."""
        self.assertEqual(taps.tohka_state(embed('popup-m81-ref')), 'unknown')
        self.assertLess(taps.tohka_shares(embed('popup-m81-ref'))['bright'], taps.TOHKA_MIN_BRIGHT)

    def test_between_the_looks_is_unknown(self):
        frame = embed('not_charged-m152-ref')
        frame[488:494, 450:540] = (40, 40, 220)   # the band is red but the ring stays plain
        self.assertEqual(taps.tohka_state(frame), 'unknown')   # one measure says glow, the other says plain: no answer
        half = embed('not_charged-m152-ref')
        half[512:518, 452:538] = (40, 40, 220)   # a red top ring, plain band
        self.assertEqual(taps.tohka_state(half), 'unknown')

    def test_the_measures_keep_a_margin_to_the_limits(self):
        """Every plain fixture is under the plain limits, every glowing one over the limits of its look."""
        for name, look in LABELS.items():
            m = taps.tohka_shares(embed(name))
            with self.subTest(name=name):
                if look == 'not_charged':
                    self.assertTrue(all(m[k] <= v for k, v in taps.TOHKA_PLAIN.items()), m)
                elif look == 'charged_red':
                    self.assertGreaterEqual(m['band_red'], taps.TOHKA_RED_BAND)
                    self.assertGreaterEqual(m['ring_red'], taps.TOHKA_RED_RING)
                else:
                    self.assertGreaterEqual(m['band_pur'], taps.TOHKA_PURPLE_BAND)
                    self.assertGreaterEqual(m['ring_pur'], taps.TOHKA_PURPLE_RING)


class Result(unittest.TestCase):
    def test_a_planned_launch_of_6_that_the_picture_cannot_read_is_not_launched(self):
        blank = embed('blank-m214-after')
        result = taps.launch_result([1, 6], blank)
        self.assertEqual(result, {'launched': 1, 'planned': 2, 'still_charged': [], 'charged_now': [], 'unknown': [6]})
        self.assertIn('unknown=[6]', taps.launch_text(result))
        self.assertEqual(taps.unknown_slots(blank), [6])
        self.assertEqual(taps.unknown_slots(blank, (1, 2)), [])

    def test_after_the_launch_the_plain_look_counts_as_launched(self):
        self.assertEqual(taps.launch_result([6], embed('not_charged-m152-ref')), {'launched': 1, 'planned': 1, 'still_charged': [], 'charged_now': []})

    def test_banked_charge_is_not_a_failure(self):
        self.assertEqual(taps.launch_result([1], embed('charged_purple-m163-ref')), {'launched': 1, 'planned': 1, 'still_charged': [], 'charged_now': [6]})

    def test_status_names_charged_and_unknown(self):
        self.assertEqual(status.charged_slots(embed('charged_purple-m219-ref')), [6])
        self.assertEqual(status.charged_unknown(embed('blank-m214-after')), [6])
        self.assertEqual(status.charged_unknown(embed('not_charged-m152-ref')), [])
        text = status.line({'enemy_cd': None}, board='ordinary', changed='no', state='battle', charged=[], charged_unknown=[6])
        self.assertIn(' charged_unknown=6', text)
        self.assertNotIn('charged_unknown', status.line({'enemy_cd': None}, board='ordinary', changed='no', state='battle', charged=[1]))


class Profile(unittest.TestCase):
    def test_the_profile_holds_the_measured_counts(self):
        import team_profile
        ally = team_profile.load(team_profile.path_of('1-29'))['engine']['ally_charge']
        self.assertEqual(ally['cap'], 1000)
        pairs = {(c['run'], c['est']): c['seen'] for c in ally['counts']}
        for run, plain, glow in (('run 5', 69, 93), ('run 6', 63, 108), ('run 7', 69, 93)):   # the operator's count against the picture: the count undercounts
            self.assertEqual(pairs[(run, plain)], 'not_charged')
            self.assertEqual(pairs[(run, glow)], 'charged')
        self.assertEqual({pairs[(run, est)] for run, est in (('run 5', 820), ('run 6', 733), ('run 7', 772))}, {'ready'})   # the dialog said enabled below 1000
        self.assertIn('dialog', ally['ready_source'])


@unittest.skipUnless(SHOTS, 'the main folder frames are not here')
class History(unittest.TestCase):
    G = SHOTS / 'gods-night' if SHOTS else None

    def read(self, path):
        image = cv2.imread(str(path))
        if image is None:
            return None
        return image if image.shape[:2] == (1170, 540) else cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA)

    def test_runs_4_to_7_reference_frames_follow_the_launch_history(self):
        """Reference frame of move N = the state after move N-1. 十香 launched in m150 m151 m153 m155 (run 4): the frame after each is plain, the frames before the next launch glow.
        Runs 5 to 7: the operator's count said 69 / 63 / 69 (plain) and 93 / 108 / 93 (glowing)."""
        want = {150: 'charged', 151: 'charged', 152: 'not_charged', 153: 'charged', 154: 'not_charged', 155: 'charged', 156: 'not_charged', 157: 'charged', 163: 'charged',
                176: 'not_charged', 177: 'not_charged', 178: 'charged', 179: 'charged',
                196: 'not_charged', 197: 'not_charged', 198: 'charged', 199: 'charged',
                216: 'not_charged', 217: 'not_charged', 218: 'charged', 219: 'charged', 384: 'not_charged', 385: 'charged', 386: 'charged'}
        for move, state in want.items():
            with self.subTest(move=move):
                self.assertEqual(taps.tohka_state(self.read(self.G / 'b' / f'm{move}.ref.png')), state)


if __name__ == '__main__':
    unittest.main()
