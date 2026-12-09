"""Work order 62: the backpack scanner never writes a capture over an existing file (see the phone tour test of the same name)."""
from pathlib import Path
import sys
import tempfile
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scan_backpack as sb


class FakeDevice:
    def __init__(self):
        self.calls = 0

    def screencap(self):
        self.calls += 1
        ok, png = cv2.imencode('.png', np.zeros((2340, 1080, 3), np.uint8))
        return png.tobytes()


class Noclobber(unittest.TestCase):
    def test_grab_refuses_an_existing_name_before_it_captures_and_keeps_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = FakeDevice()
            scanner = sb.Scanner(device, tmp, reader=None)
            scanner.grab('grid-001.png')
            saved = (Path(tmp) / 'grid-001.png').read_bytes()
            with self.assertRaises(sb.ScanStop):
                scanner.grab('grid-001.png')
            self.assertEqual(device.calls, 1)
            self.assertEqual((Path(tmp) / 'grid-001.png').read_bytes(), saved)
            scanner.grab()   # no name: nothing is written, the frame is only read
            self.assertEqual(device.calls, 2)

    def test_the_stop_frame_does_not_replace_a_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            scanner = sb.Scanner(FakeDevice(), tmp, reader=None)
            scanner.last_frame = np.zeros((2340, 1080, 3), np.uint8)
            with self.assertRaises(sb.ScanStop) as first:
                scanner.stop_with('first')
            name = str(first.exception).split('frame ')[-1].rstrip(')')
            (Path(tmp) / name).write_bytes(b'kept')
            with self.assertRaises(sb.ScanStop):
                scanner.stop_with('second')   # the same second: the file stays
            self.assertEqual((Path(tmp) / name).read_bytes(), b'kept')

    def test_slot_frames_are_written_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            scanner = sb.Scanner(FakeDevice(), tmp, reader=None)
            scanner.write_new('s00001-grid.png', b'first')
            with self.assertRaises(sb.ScanStop):
                scanner.write_new('s00001-grid.png', b'second')
            self.assertEqual((Path(tmp) / 's00001-grid.png').read_bytes(), b'first')


if __name__ == '__main__':
    unittest.main()
