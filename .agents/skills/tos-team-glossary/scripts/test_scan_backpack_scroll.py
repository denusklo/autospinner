"""Slow offline tests of scan_backpack.py: scrolling, continuity, resume (many slots, about 30 s).

Same fake adb and saved frames as test_scan_backpack.py; skipped when the local archive is absent.
"""
import unittest

import cv2

import scan_backpack as sb
import inventory as inv
from test_scan_backpack import Base, CARDS, FakeDevice, need_archive, read_image, scroll_world


@need_archive
class ScrollScan(Base):
    def test_scroll_continuity_and_absolute_slot_numbers(self):
        grids, offsets = scroll_world()
        device = FakeDevice(grids, read_image(str(CARDS / '0001-detail.png')), offsets)
        scanner = self.scanner(device, max_slots=48)
        result = scanner.scan()
        self.assertEqual(result['new'], 48)
        self.assertEqual(device.presses, list(range(1, 49)))  # the fake derives the slot from its own offsets
        self.assertGreater(device.pos, 0)
        allowed = {'press', 'back', 'swipe'}
        self.assertTrue({i[0] for i in device.inputs} <= allowed)

    def test_lost_scroll_continuity_stops(self):
        grids, offsets = scroll_world()
        device = FakeDevice(grids, read_image(str(CARDS / '0001-detail.png')), offsets)
        real = device.swipe

        def jump(x1, y1, x2, y2, ms):
            real(x1, y1, x2, y2, ms)
            if y1 > y2:
                device.pos = 5  # skip four screens
        device.swipe = jump
        with self.assertRaisesRegex(sb.ScanStop, 'continuity'):
            self.scanner(device, max_slots=80).scan()

    def test_resume_skips_recorded_slots_and_checks_the_overlap(self):
        grids, offsets = scroll_world()
        detail = read_image(str(CARDS / '0001-detail.png'))
        first = FakeDevice(grids, detail, offsets)
        self.scanner(first, max_slots=33).scan()  # past the first scroll
        self.assertEqual(first.presses, list(range(1, 34)))
        self.assertGreater(first.pos, 0)
        second = FakeDevice(grids, detail, offsets, pos=first.pos)  # the phone stays where it was
        result = self.scanner(second, max_slots=5).scan()
        self.assertEqual(second.presses, [34, 35, 36, 37, 38])
        self.assertEqual(result['new'], 5)
        # The resume starts with swipes down to the top, then goes forward again.
        self.assertEqual(second.inputs[0][0], 'swipe')
        self.assertLess(second.inputs[0][1], second.inputs[0][2])

    def test_three_refused_slots_in_a_row_stop_the_run(self):
        grids, offsets = scroll_world()

        def refusing(*a, **k):
            raise ValueError('Not a recognized card detail screen.')
        device = FakeDevice(grids, read_image(str(CARDS / '0001-detail.png')), offsets)
        with self.assertRaisesRegex(sb.ScanStop, 'Recording failed'):
            self.scanner(device, recorder=refusing, max_slots=12).scan()
        self.assertLessEqual(len(device.presses), 8)


if __name__ == '__main__':
    unittest.main()
