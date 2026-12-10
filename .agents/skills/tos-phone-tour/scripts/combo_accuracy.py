"""Accuracy table of the combo reader against the planned combos of recorded turns (work order 66). Offline.

Usage: python combo_accuracy.py [--shots DIR] [--every N] [--sparse SECONDS] [FOLDER ...]
For every VIDEO.mp4 in the folders (default: the sessions arena-1209, arena-task/run8..run13, relic-run under --shots) that has
a solver log (VIDEO.log or VIDEOplan.log) the table gives: seen (highest counter), planned (combos= of the log), the steps of the
counter, and the verdict
  equal    seen == planned
  more     seen > planned (new runes fall in and make more combos than the solver can see; this is normal)
  fewer    seen < planned (the move did not make all planned combos, or the recording ended early)
  nothing  no counter in the recording (damaged file, or it ends before the dissolve)
--sparse S also reads the video the way a live turn sees it: one frame every S seconds from the release (the first frame of
the counter is not known, so it starts at frame 0), over 20 start offsets, and gives how often the highest number is found.
"""
import argparse
import os
from pathlib import Path
import sys

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import combo
import combo_video

DEFAULT_FOLDERS = ['arena-1209', 'arena-task/run8', 'arena-task/run9', 'arena-task/run10', 'arena-task/run11',
                   'arena-task/run12', 'arena-task/run13', 'relic-run']


def log_of(video):
    for name in (f'{video.stem}.log', f'{video.stem}plan.log'):
        if (video.parent / name).is_file():
            return video.parent / name
    return None


def sparse_hits(video, every_s, top):
    """Share of the start offsets for which a sparse sample (one frame every EVERY_S seconds) still finds TOP."""
    capture = cv2.VideoCapture(str(video))
    fps = capture.get(cv2.CAP_PROP_FPS) or 50.0
    gap = max(1, round(every_s * fps))
    frames = {}
    index = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        if index % 2 == 0:
            reading = combo.read(frame)
            frames[index] = reading.value if reading else None
        index += 1
    hit = n = 0
    for offset in range(0, gap, max(1, gap // 20)):
        values = [v for i, v in frames.items() if i % gap == (offset // 2) * 2 % gap and v is not None]
        n += 1
        hit += bool(values) and max(values) == top
    return hit, n


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('folders', nargs='*')
    p.add_argument('--shots', default=os.environ.get('TOS_SHOTS') or combo.DEFAULT_SHOTS)
    p.add_argument('--every', type=int, default=2)
    p.add_argument('--sparse', type=float)
    a = p.parse_args(argv)
    folders = [Path(a.shots) / f for f in (a.folders or DEFAULT_FOLDERS)]
    rows, tally = [], {}
    for folder in folders:
        for video in sorted(folder.glob('*.mp4')):
            log = log_of(video)
            if log is None:
                continue
            try:
                found, total = combo_video.read_video(video, a.every)
            except ValueError:
                rows.append((video, None, None, [], 'unreadable file'))
                tally['unreadable'] = tally.get('unreadable', 0) + 1
                continue
            planned = combo_video.planned_of(log)
            seen = max((r.value for _, r in found), default=None)
            steps = combo_video.steps_of(found)
            if seen is None:
                verdict = 'nothing'
            elif planned is None:
                verdict = 'no plan'
            else:
                verdict = 'equal' if seen == int(planned) else 'more' if seen > int(planned) else 'fewer'
            tally[verdict] = tally.get(verdict, 0) + 1
            extra = ''
            if a.sparse and seen is not None:
                hit, n = sparse_hits(video, a.sparse, seen)
                extra = f' sparse={hit}/{n}'
            rows.append((video, seen, planned, steps, verdict + extra))
            print(f'{video.parent.name}/{video.stem:6} seen={seen if seen is not None else "?":>2} planned={planned or "?":>2} '
                  f'{verdict}{extra}  steps={",".join(map(str, steps))}', flush=True)
    print('SUMMARY ' + ' '.join(f'{k}={v}' for k, v in sorted(tally.items())) + f' turns={len(rows)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
