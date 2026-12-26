"""Work order 89, item 8: after the move the picture says which portraits still glow; the drag log and STATUS report launched=n / still_charged=[slots] (no retry by the tool).

Replay-proven on the recorded frames of 2026-12-15 (main folder phone/screenshots/gods-night, read only; skipped when they are not there):
  m98-after.png: 為歌姬獻上喝采 W6, `taps=3/3` was logged, the banner said 200兆 (two launches fired), slot 2 still glows;
  m91..m103 after frames and the m31..m100 reference frames: the glow of slots 1, 2, 6 matches the hearts of the run (launched members are dark, banked ones glow).
NOT proven here: a live move with the new line (the picture test reads frames of the same phone and the same game; no move was sent with the tool carrying it).
"""
import os
from pathlib import Path
import subprocess as sp
import sys
import unittest

import cv2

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
G = SHOTS / 'gods-night' if SHOTS else None


def frame(path):
    image = cv2.imread(str(path))
    return image if image.shape[:2] == (1170, 540) else cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA)


class Result(unittest.TestCase):
    """The result of a planned launch against a frame (synthetic frames: the arithmetic and the failure case)."""
    def test_arithmetic(self):
        import numpy as np
        dark = np.zeros((1170, 540, 3), np.uint8)
        dark[512:590, 452:538:2] = (110, 110, 110)    # work order 94: slot 6 needs bright portrait art to read as not charged (a black or dimmed frame is unknown); grey stripes are plain
        dark[512:590, 453:538:2] = (200, 200, 200)
        self.assertEqual(taps.launch_result([1, 2, 6], dark), {'launched': 3, 'planned': 3, 'still_charged': [], 'charged_now': []})
        lit = dark.copy()
        lit[488:512, 90:180] = (40, 40, 220)   # a red aura above slot 2
        self.assertEqual(taps.launch_result([1, 2, 6], lit), {'launched': 2, 'planned': 3, 'still_charged': [2], 'charged_now': [2]})
        self.assertEqual(taps.launch_result([1], lit), {'launched': 1, 'planned': 1, 'still_charged': [], 'charged_now': [2]})   # banked, not planned: not a failure
        self.assertIsNone(taps.launch_result([1, 2], np.zeros((10, 10, 3), np.uint8)))   # a frame that is no battle frame: no result, never an exception
        self.assertEqual(taps.launch_text(None), '')
        self.assertEqual(taps.launch_text(None, expected=True), ' unsure', 'work order 115 (review 89 round 3 L3): a move with taps and no result says so')
        self.assertEqual(taps.launch_text({}, expected=True), ' unsure')
        self.assertEqual(taps.launch_text({'launched': 3, 'planned': 3, 'still_charged': [], 'charged_now': []}, expected=True), ' launched=3/3 still_charged=[] charged_now=[]')
        self.assertEqual(taps.launch_text({'launched': 2, 'planned': 3, 'still_charged': [2], 'charged_now': [2]}), ' launched=2/3 still_charged=[2] charged_now=[2]')

    def test_slot_three_is_never_an_attacker(self):
        """琴里 has red hair: her band reads 0.14 to 0.15 all the time. It must not count."""
        self.assertNotIn(3, taps.ATTACKER_SLOTS)


@unittest.skipIf(G is None or not (G / 'm98-after.png').is_file(), 'the recordings of 2026-12-15 (gods-night) are not on this machine')
class Frames(unittest.TestCase):
    def test_m98_the_launch_that_did_not_fire(self):
        """The case that the tap stream could not see: taps=3/3, banner 200兆, slot 2 still glowing."""
        result = taps.launch_result([1, 2, 6], frame(G / 'm98-after.png'))
        self.assertEqual(result, {'launched': 2, 'planned': 3, 'still_charged': [2], 'charged_now': [2]})

    def test_the_after_frames_of_the_diva_run(self):
        """Planned launches of each move (the drag log) against the glow after it. m92 and m96 launch fewer than the charged members: the banked ones keep glowing."""
        expected = {  # move: (planned slots, glowing attackers after)
            91: ([1, 2, 6], []), 92: ([1], [2, 6]), 93: ([1, 2, 6], []), 94: ([1], []), 95: ([1, 2, 6], []), 96: ([1, 2], [6]),
            97: ([1, 2, 6], []), 98: ([1, 2, 6], [2]), 99: ([2, 1, 6], []), 100: ([2, 1, 6], []), 103: ([1, 2, 6], []),
        }
        for move, (planned, now) in expected.items():
            with self.subTest(move=move):
                result = taps.launch_result(planned, frame(G / f'm{move}-after.png'))
                self.assertEqual(result['charged_now'], now)
                self.assertEqual(result['still_charged'], [s for s in sorted(planned) if s in now])

    def test_the_reference_frames_before_the_move(self):
        """The glow before the move: the casts that charge (士道) light the members; a launched member is dark. Frames of the run, truth read from the pictures."""
        expected = {31: [1, 2, 6], 33: [], 40: [1], 41: [1, 2, 6], 44: [1, 2, 6], 45: [], 90: [1, 2, 6], 93: [2, 6], 99: [2], 100: [1, 2, 6]}
        for move, now in expected.items():
            with self.subTest(move=move):
                self.assertEqual(taps.glowing_slots(frame(G / 'b' / f'm{move}.ref.png')), now)

    def test_margin_between_glow_and_dark(self):
        """The shares of the three attackers on the frames above: every glow is at least 0.2, every dark band at most 0.02 (the limits are 0.06 and 0.02)."""
        glow, dark = [], []
        for move in (31, 41, 44, 90, 93, 99, 100):
            shares = taps.glow_shares(frame(G / 'b' / f'm{move}.ref.png'))
            for slot in taps.ATTACKER_SLOTS:
                (glow if slot in taps.glowing_slots(frame(G / 'b' / f'm{move}.ref.png')) else dark).append(shares[slot])
        self.assertGreaterEqual(min(glow), 0.2)
        self.assertLessEqual(max(dark), 0.02)

    def test_the_bright_background_of_the_free_stage(self):
        """Review 89 round 2 (H2): on the free custom stage a glowing portrait reads 0.10 to 0.24, a dark one 0.00. The first limit 0.12 called m66 slot 2 (log taps=2/2, red frame)
        dark: 'launched=2/2 still_charged=[]'. Now it is charged; the plain frames stay dark."""
        for move, now in {60: [], 61: [2, 6], 62: [2, 6], 63: [2, 6], 64: [2, 6], 65: [], 66: [2], 67: [2, 6], 68: [], 69: []}.items():
            with self.subTest(move=move):
                self.assertEqual(taps.glowing_slots(frame(G / f'm{move}-after.png')), now)
                self.assertEqual(taps.unsure_slots(frame(G / f'm{move}-after.png')), [])
        self.assertEqual(taps.launch_result([1, 2], frame(G / 'm66-after.png')), {'launched': 1, 'planned': 2, 'still_charged': [2], 'charged_now': [2]})

    def test_no_reading_of_the_saved_frames_lies_between_the_limits(self):
        """The readings of slots 1 and 2 on every fifth of the 400 after and reference frames of gods-night: none between DARK_MAX and GLOW_MIN (none on all 400 frames, 2026-12-27: 26 s)."""
        seen = 0
        for path in (sorted(G.glob('m*-after.png')) + sorted((G / 'b').glob('m*.ref.png')))[::5]:
            image = cv2.imread(str(path))
            if image is None:
                continue
            small = cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA)
            shares = taps.glow_shares(small)
            import marks
            buoy = marks.find_buoy(small)   # work order 93: the 起動浮標 (a yellow rhombus) lies over one portrait on the buoy waves (贋造 W2, m392 to m396): its reading is no glow reading
            for slot in (1, 2):   # work order 94: slot 6 (十香) has her own reader (taps.tohka_state, test_wo94_tohka.py): purple and red looks
                if slot == buoy:
                    continue
                seen += 1
                self.assertFalse(taps.DARK_MAX < shares[slot] < taps.GLOW_MIN, (path.name, slot, shares[slot]))
        self.assertGreater(seen, 100)

    def test_an_unsure_reading_gives_no_launch_result(self):
        import numpy as np
        frame_ = np.zeros((1170, 540, 3), np.uint8)
        frame_[488:500, 90:180] = (40, 40, 220)   # half of the band: share 0.5 is glowing
        frame_[488:490, 180:270] = (40, 40, 220)   # 2 of 24 rows: 0.083 is glowing too
        frame_[488:489, 270:360] = (40, 40, 220)   # not a slot of ours
        self.assertIsNotNone(taps.launch_result([1], frame_))
        edge = np.zeros((1170, 540, 3), np.uint8)
        edge[488:489, 0:90] = (40, 40, 220)   # 1 of 24 rows = 0.042 on slot 1: between the limits
        self.assertEqual(taps.unsure_slots(edge), [1])
        self.assertIsNone(taps.launch_result([1, 2, 6], edge))

    def test_status_adds_charged_only_on_request(self):
        import inspect
        self.assertIs(inspect.signature(status.build).parameters['charged_on'].default, False)   # another team's red hair must not print charged=

    def test_status_names_the_charged_slots(self):
        frame_after = frame(G / 'm98-after.png')
        self.assertEqual(status.charged_slots(frame_after), [2])
        text = status.line({'enemy_cd': None}, board='ordinary', changed='no', state='battle', charged=[2])
        self.assertIn(' charged=2', text)
        self.assertNotIn('charged=', status.line({'enemy_cd': None}, board='ordinary', changed='no', state='battle', charged=[]))   # unchanged lines stay unchanged


class StatusUnsure(unittest.TestCase):
    def test_status_says_when_the_picture_does_not_decide(self):
        """Review 89 round 3 (L3): an unsure frame printed no charged= at all, as a frame on which nothing glows."""
        import numpy as np
        edge = np.zeros((1170, 540, 3), np.uint8)
        self.assertEqual(status.charged_slots(edge), [])
        edge[488:489, 0:90] = (40, 40, 220)   # 0.042 on slot 1: between the limits
        self.assertEqual(status.charged_slots(edge), ['?'])
        self.assertIn(' charged=?', status.line({'enemy_cd': None}, board='ordinary', changed='no', state='battle', charged=status.charged_slots(edge)))


if __name__ == '__main__':
    unittest.main()
