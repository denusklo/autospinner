"""Maximum combo of a recorded turn, read from its screen recording (work order 66). Offline; no phone, no input.

Usage: python combo_video.py VIDEO [VIDEO ...] [--plan-log LOG] [--every N] [--box BONUS] [--steps]
  VIDEO       a screenrecord file of one turn (540x1170, the size of the frames that drag.py captures)
  --plan-log  the solver log of that move: adds combos_planned=<n> and delta=<seen - planned>
  --every N   read every N-th frame (default 2: about 40 ms; the last number stays on screen for about 2 s)
  --box BONUS a team box that adds BONUS combos per combo (Pandora's box: 6): also prints box_per_combo=<seen / (1 + BONUS)>
  --steps     print the numbers in the order in which the counter showed them

Output, one line per video:
  COMBO_MAX=<n or ?> frames=<read> seen_from=<frame> steps=<2,3,..> step=<size of the largest jump> [combos_planned=.. delta=..]
`?` means that the recording holds no frame with a readable counter (the recording ended before the dissolve, or it started
after it). The counter is the number the game draws; the plan counts only the combos that the solver can see, so the counter
is usually the higher number (new runes fall in and can make more combos).
How the box shows: with Pandora's box (6 more combos per combo) the counter climbs in steps of 7, so `step=7` and
`box_per_combo` is the number of real combos. Without the box every step is 1.
"""
import argparse
from pathlib import Path
import sys

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import combo


def read_video(path, every=2):
    """[(frame index, Reading)] of the frames that show a counter."""
    capture = cv2.VideoCapture(str(path))
    if capture.get(cv2.CAP_PROP_FRAME_COUNT) <= 0:
        raise ValueError(f'cannot read the video {path} (damaged or not a recording)')
    found, index = [], 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        if index % every == 0:
            reading = combo.read(frame)
            if reading is not None:
                found.append((index, reading))
        index += 1
    return found, index


def steps_of(found):
    """The numbers in the order of first sight, a number that was already shown is not repeated."""
    order = []
    for _, reading in found:
        if not order or order[-1] != reading.value:
            if reading.value not in order:
                order.append(reading.value)
    return order


def planned_of(path):
    import status
    text = Path(path).read_text(encoding='utf-8-sig', errors='replace')
    return status.planned_combos(text)


def describe(path, found, total, plan_log=None, box=None, show_steps=True):
    values = [r.value for _, r in found]
    top = max(values) if values else None
    order = steps_of(found)
    jumps = [b - a for a, b in zip(order, order[1:])]
    parts = [f'COMBO_MAX={top if top is not None else "?"}', f'frames={total}',
             f'seen_from={found[0][0] if found else "?"}']
    if show_steps and order:
        parts.append('steps=' + ','.join(map(str, order)))
    if jumps:
        parts.append(f'step={max(jumps)}')
    if plan_log is not None and Path(plan_log).is_file():
        planned = planned_of(plan_log)
        if planned is not None:
            parts.append(f'combos_planned={planned}')
            if top is not None:
                parts.append(f'delta={top - int(planned)}')
    if box is not None and top is not None:
        parts.append(f'box_per_combo={top / (1 + box):g}')
    return ' '.join(parts) + f' video={path}'


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('videos', nargs='+', type=Path)
    p.add_argument('--plan-log', type=Path)
    p.add_argument('--every', type=int, default=2)
    p.add_argument('--box', type=int, help='combos that the team box adds per combo (Pandora: 6)')
    p.add_argument('--steps', action='store_true', help='(kept for clarity: the steps are printed by default)')
    a = p.parse_args(argv)
    if a.every < 1:
        p.error('--every must be 1 or more')
    code = 0
    for video in a.videos:
        try:
            found, total = read_video(video, a.every)
        except ValueError as error:
            print(f'COMBO_MAX=? error={error}')
            code = 1
            continue
        print(describe(video, found, total, a.plan_log, a.box))
    return code


if __name__ == '__main__':
    sys.exit(main())
