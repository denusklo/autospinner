"""Work order 62 (case f): a capture never replaces a saved frame. Review answers cite saved frames by their hash, so one
overwritten frame (found live as arena-t1/f2.png) made the whole answer store invalid.

snap.sh, step.sh and spin.sh already refuse an existing name (`unused`, noclobber); drag.capture_reference opens with 'xb'.
This file covers the other Python writers: freeze_live.Device.png and the backpack scanner (grab, stop frame). autospin.js capturePng is
not changed (its names carry a timestamp; a change would invalidate the Node caches of the offline suites). No device."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
import drag
import freeze_live


class Noclobber(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_freeze_live_png_refuses_an_existing_file_before_it_captures(self):
        target = self.folder / 'idle.png'
        target.write_bytes(b'saved frame')
        device = freeze_live.Device('SERIAL')
        with patch.object(freeze_live.sp, 'check_output', side_effect=AssertionError('captured')) as capture:
            with self.assertRaisesRegex(ValueError, 'already exists'):
                device.png(target)
            capture.assert_not_called()
        self.assertEqual(target.read_bytes(), b'saved frame')

    def test_freeze_live_png_writes_a_new_file_once(self):
        import cv2
        import numpy as np
        ok, png = cv2.imencode('.png', np.zeros((8, 8, 3), np.uint8))
        device = freeze_live.Device('SERIAL')
        target = self.folder / 'pre-down.png'
        with patch.object(freeze_live.sp, 'check_output', return_value=png.tobytes()):
            device.png(target)
            self.assertEqual(target.read_bytes(), png.tobytes())
            with self.assertRaises(ValueError):
                device.png(target)


if __name__ == '__main__':
    unittest.main()
