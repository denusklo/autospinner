"""Work order 60 round 2 (review M2): the one test that runs the REAL OCR model (no cache). Slow tier, needs the local screenshots
(TOS_SHOTS; skipped without them). A new model or library that stops reading the labels fails here, whatever the cache says."""
import os
import unittest
from pathlib import Path

import ocr   # not ocr_cache.install(): RapidOCR is the real class

SHOTS = Path(os.environ.get('TOS_SHOTS') or Path(__file__).resolve().parents[4] / 'phone/screenshots')
FRAME = SHOTS / 'enota4-20261203-001504/p4-after.png'


@unittest.skipUnless(FRAME.is_file(), 'local screenshot archive not present (set TOS_SHOTS)')
class RealModel(unittest.TestCase):
    def test_the_real_model_reads_the_labels_of_a_saved_screen(self):
        boxes = ocr.read_boxes(FRAME, None)
        lines = [ocr.normalize(box['text']) for box in boxes]
        for label in ('隊伍資訊', '關卡資訊', '第四話 莫名的危機'):
            self.assertTrue(any(ocr.contains(line, ocr.normalize(label)) for line in lines), (label, lines))


if __name__ == '__main__':
    unittest.main()
