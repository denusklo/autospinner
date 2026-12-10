"""Cut the digit templates of the combo counter reader (combo.py) from recorded turns (work order 66).

Usage: python make_combo_templates.py [--shots DIR] [--out DIR] [--check]
Each template is a grey crop of one settled digit, cut from one frame of a screen recording (540x1170, `screenrecord`, the
size of the raw frames that drag.py captures after a drag). SOURCES lists video (or PNG), frame number and the box (x0, y0, x1, y1) in
the counter area ROI (combo.ROI). `--check` compares the stored files with a fresh cut and exits 1 on a difference.
The videos live under phone/screenshots (local data, not in Git): the stored templates in fixtures/combo are what the tests use.
"""
import argparse
import os
from pathlib import Path
import sys

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import combo

# digit: (video under screenshots, frame, box in ROI). The tens digit '1' of "10" and the single '1' differ (italic, upright).
SOURCES = {
    '0': ('arena-1209/v1.mp4', 669, (144, 76, 182, 138)),
    '1': ('arena-1209/v1.mp4', 669, (110, 76, 140, 138)),
    '1b': ('arena-1209/c2b.mp4', 998, (150, 74, 176, 138)),
    '2': ('arena-1209/u4.mp4', 691, (144, 76, 184, 138)),
    '3': ('arena-1209/u4.mp4', 709, (142, 72, 182, 138)),
    '4': ('arena-1209/u3.mp4', 632, (142, 76, 182, 138)),
    '5': ('arena-1209/t5.mp4', 658, (144, 76, 182, 138)),
    '6': ('arena-1209/v4.mp4', 789, (144, 76, 184, 138)),
    '7': ('arena-1209/t6.mp4', 728, (144, 76, 184, 138)),
    '8': ('arena-1209/y6.mp4', 619, (144, 76, 182, 138)),
    '9': ('arena-1209/u1.mp4', 589, (144, 76, 182, 138)),
    # crisp digits of full-size captures (1080x2340, scaled to 540x1170): frame number None = a PNG, not a video
    '3b': ('20260711-224316_after-spin.png', None, (142, 76, 182, 138)),
    '4b': ('20260711-231911_after-spin.png', None, (136, 74, 178, 136)),
    '6b': ('relics-20261204-1121/rank1/w4-observed.png', None, (144, 76, 184, 138)),
    '7b': ('arena-run-20261203-193524/b3/wood-post.png', None, (144, 76, 184, 138)),
}


def cut(shots, name):
    video, index, (x0, y0, x1, y1) = SOURCES[name]
    if index is None:
        return combo.roi_of(cv2.imread(str(Path(shots) / video)))[y0:y1, x0:x1].copy()
    cap = cv2.VideoCapture(str(Path(shots) / video))
    for _ in range(index + 1):      # read in order: seeking in H.264 is not exact
        ok, frame = cap.read()
        if not ok:
            raise SystemExit(f'cannot read frame {index} of {video}')
    return combo.roi_of(frame)[y0:y1, x0:x1].copy()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--shots', default=os.environ.get('TOS_SHOTS') or combo.DEFAULT_SHOTS)
    p.add_argument('--out', type=Path, default=combo.TEMPLATES)
    p.add_argument('--check', action='store_true')
    a = p.parse_args(argv)
    bad = 0
    for name in SOURCES:
        image = cut(a.shots, name)
        target = a.out / f'digit-{name}.png'
        if a.check:
            old = cv2.imread(str(target), cv2.IMREAD_GRAYSCALE)
            same = old is not None and old.shape == image.shape and (old == image).all()
            print(('same  ' if same else 'DIFF  ') + target.name)
            bad += not same
        else:
            a.out.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(target), image)
            print('wrote', target)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
