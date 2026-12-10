"""Work order 66: the combo counter reader (combo.py), the video tool (combo_video.py) and combos_seen in STATUS.
No device, no input. Frames: fixtures/combo/frames (counter areas cut from recorded turns and from full-size captures)."""
import io
import os
from contextlib import redirect_stdout
from pathlib import Path
import re
import tempfile
import unittest

import cv2
import numpy as np

import combo
import combo_video
import status

HERE = Path(__file__).resolve().parent
FRAMES = sorted((HERE / 'fixtures' / 'combo' / 'frames').glob('*.png'))
SHOTS = Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone' / 'screenshots')


def expected(path):
    m = re.match(r'v(\d+)-', path.name)
    return int(m.group(1)) if m else None


def frame_with(area, size=(540, 1170)):
    """A black BGR frame of the capture size with the counter area pasted at its place."""
    frame = np.zeros((size[1], size[0], 3), np.uint8)
    x0, y0, x1, y1 = combo.ROI
    frame[y0:y1, x0:x1] = cv2.cvtColor(area, cv2.COLOR_GRAY2BGR)
    return frame


class Reader(unittest.TestCase):
    def test_every_template_exists_and_is_a_digit_sized_crop(self):
        for name in combo.NAMES:
            image = cv2.imread(str(combo.TEMPLATES / f'digit-{name}.png'), cv2.IMREAD_GRAYSCALE)
            self.assertIsNotNone(image, name)
            self.assertTrue(24 <= image.shape[1] <= 48 and 56 <= image.shape[0] <= 70, (name, image.shape))

    def test_fixture_frames_read_as_named_and_frames_without_a_counter_read_as_nothing(self):
        self.assertGreaterEqual(len(FRAMES), 18)
        for path in FRAMES:
            with self.subTest(path.name):
                area = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
                reading = combo.read_area(area)
                want = expected(path)
                self.assertEqual(reading.value if reading else None, want)
                if path.name.startswith(('v10-', 'v15-', 'none-u4-100', 'v7-real')):
                    # the same through the whole-frame entry point, at the capture size and at the full screen size
                    self.assertEqual(combo.seen([frame_with(area)]), want)
                    big = cv2.resize(frame_with(area), (1080, 2340), interpolation=cv2.INTER_CUBIC)
                    self.assertEqual(combo.seen([big]), want)

    def test_an_empty_black_noisy_or_foreign_frame_reads_as_nothing(self):
        rng = np.random.default_rng(66)
        for area in (np.zeros((170, 370), np.uint8), np.full((170, 370), 255, np.uint8),
                     rng.integers(0, 255, (170, 370), dtype=np.uint8)):
            self.assertIsNone(combo.read_area(area))
        self.assertIsNone(combo.seen([np.zeros((100, 100, 3), np.uint8)]), 'a frame of another size is no counter')
        self.assertIsNone(combo.seen([]))

    def test_the_highest_number_of_the_sequence_wins_and_a_late_frame_changes_nothing(self):
        by = {expected(p): cv2.imread(str(p), cv2.IMREAD_GRAYSCALE) for p in FRAMES if expected(p)}
        none = cv2.imread(str(next(p for p in FRAMES if p.name.startswith('none'))), cv2.IMREAD_GRAYSCALE)
        frames = [frame_with(by[3]), frame_with(by[9]), frame_with(by[6]), frame_with(none)]
        self.assertEqual(combo.seen(frames), 9)
        self.assertEqual(combo.seen(frames[3:]), None)

    def test_a_digit_out_of_its_slot_is_not_read(self):
        area = cv2.imread(str(next(p for p in FRAMES if p.name.startswith('v9-'))), cv2.IMREAD_GRAYSCALE)
        self.assertEqual(combo.read_area(area).value, 9)
        for shift in (-60, 30):
            moved = np.roll(area, shift, axis=1)
            self.assertIsNone(combo.read_area(moved), shift)

    def test_two_digits_need_the_right_distance_and_no_leading_zero(self):
        ten = cv2.imread(str(next(p for p in FRAMES if p.name.startswith('v10-'))), cv2.IMREAD_GRAYSCALE)
        self.assertEqual(combo.read_area(ten).digits, '10')
        t = {n: combo.templates()[n][1][1] for n in ('0', '5', '1')}   # scale 1.0

        def compose(left, right, gap):
            area = np.full((170, 370), 128, np.uint8)
            for digit, centre in ((left, 163 - gap), (right, 163)):
                h, w = t[digit].shape
                area[107 - h // 2:107 - h // 2 + h, centre - w // 2:centre - w // 2 + w] = t[digit]
            return area
        self.assertEqual(combo.read_area(compose('1', '5', 38)).value, 15)
        self.assertIsNone(combo.read_area(compose('1', '5', 80)), 'digits too far apart are two separate things')
        self.assertIsNone(combo.read_area(compose('0', '5', 38)), 'a number does not start with 0')

    def test_three_digits_read_in_the_assumed_layout_but_that_layout_is_not_proven(self):
        # No recording has a counter of three digits (a box that adds 6 combos per combo can make one). The layout (numbers grow to
        # the left, 38 px apart) is an assumption from the two-digit counters: this test only pins what the code does with it.
        t = {n: combo.templates()[n][1][1] for n in ('1', '4', '7')}
        area = np.full((170, 370), 128, np.uint8)
        for digit, centre in (('1', 163 - 76), ('4', 163 - 38), ('7', 163)):
            h, w = t[digit].shape
            area[107 - h // 2:107 - h // 2 + h, centre - w // 2:centre - w // 2 + w] = t[digit]
        reading = combo.read_area(area)
        self.assertEqual(reading.value if reading else None, 147)


class Status(unittest.TestCase):
    def test_combos_seen_is_a_question_mark_without_a_counter_and_the_number_with_one(self):
        data = status.UNKNOWN
        self.assertIn(' combos_seen=? ', status.line(data, state='battle') + ' ')
        self.assertIn(' combos_seen=9 ', status.line(data, state='battle', combos=9) + ' ')
        self.assertIn(' combos_seen=10 combos_planned=8', status.line(data, state='battle', combos=10, planned='8'))

    def test_the_post_drag_frames_of_a_turn_give_the_highest_number(self):
        import turn
        by = {expected(p): cv2.imread(str(p), cv2.IMREAD_GRAYSCALE) for p in FRAMES if expected(p)}
        post = turn.PostSamples()
        self.assertIsNone(post.combos_seen())
        for value in (2, 7, 5):
            frame = frame_with(by[value])
            post.add(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes())
        self.assertEqual(post.combos_seen(), 7)
        late = turn.PostSamples()
        late.add(bytes(540 * 1170 * 3))
        self.assertIsNone(late.combos_seen())


class Video(unittest.TestCase):
    def write(self, folder, values):
        """A small recording: black frames, then the fixture counters of VALUES one after the other."""
        by = {expected(p): cv2.imread(str(p), cv2.IMREAD_GRAYSCALE) for p in FRAMES if expected(p)}
        path = Path(folder) / 'turn.mp4'
        out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'mp4v'), 25, (540, 1170))
        if not out.isOpened():
            self.skipTest('this OpenCV build cannot write mp4')
        for _ in range(6):
            out.write(frame_with(np.zeros((170, 370), np.uint8)))
        for value in values:
            for _ in range(6):
                out.write(frame_with(by[value]))
        out.release()
        return path

    def test_the_maximum_and_the_steps_of_a_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            video = self.write(folder, (2, 3, 5, 6, 7))
            log = Path(folder) / 'turn.log'
            log.write_text('[TOS] SOLVE ms=1 engine=x start=1,1 moves=3 first=5 combos=6 chains=1\n', encoding='utf-8')
            found, total = combo_video.read_video(video, 1)
            self.assertEqual(total, 36)
            self.assertEqual(combo_video.steps_of(found), [2, 3, 5, 6, 7])
            line = combo_video.describe(video, found, total, log, box=6)
            self.assertIn('COMBO_MAX=7 ', line)
            self.assertIn('steps=2,3,5,6,7', line)
            self.assertIn('step=2', line)
            self.assertIn('combos_planned=6 delta=1', line)
            self.assertIn('box_per_combo=1', line)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(combo_video.main([str(video), '--plan-log', str(log)]), 0)
            self.assertIn('COMBO_MAX=7', out.getvalue())

    def test_a_recording_without_a_counter_and_a_damaged_file_say_so(self):
        with tempfile.TemporaryDirectory() as folder:
            video = self.write(folder, ())
            found, total = combo_video.read_video(video, 1)
            self.assertIn('COMBO_MAX=? ', combo_video.describe(video, found, total))
            bad = Path(folder) / 'bad.mp4'
            bad.write_bytes(b'not a video')
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(combo_video.main([str(bad)]), 1)
            self.assertIn('COMBO_MAX=? error=', out.getvalue())

    def test_the_box_shows_as_steps_of_seven(self):
        # the counter of a turn with Pandora's box climbs 7, 14, 21: the step is 7 and box_per_combo is the real number of combos
        class R:
            def __init__(self, value):
                self.value = value
        found = [(i, R(v)) for i, v in enumerate((7, 14, 14, 21))]
        line = combo_video.describe('x.mp4', found, 100, box=6)
        self.assertIn('COMBO_MAX=21 ', line)
        self.assertIn('step=7', line)
        self.assertIn('box_per_combo=3', line)


@unittest.skipUnless((SHOTS / 'arena-1209' / 'u4.mp4').is_file(), 'the recorded turns are not on this machine')
class Recorded(unittest.TestCase):
    def test_two_recorded_turns(self):
        # u4: the counter climbs 1 to 9 (the solver planned 6: new runes fell in); v1: it reaches the two-digit 10.
        # Every 6th frame only (a short drop-in digit such as 4 can be missed, so the steps are checked as a rising subset).
        for name, top in (('u4', 9), ('v1', 10)):
            with self.subTest(name):
                found, _ = combo_video.read_video(SHOTS / 'arena-1209' / f'{name}.mp4', 6)
                steps = combo_video.steps_of(found)
                self.assertEqual(max(r.value for _, r in found), top)
                self.assertEqual(steps, sorted(steps))
                self.assertTrue(set(steps) <= set(range(1, top + 1)) and {2, top} <= set(steps), steps)


if __name__ == '__main__':
    unittest.main()
