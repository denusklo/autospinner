"""Work order 93: replay the special-cell gate (PreTouch) on the recorded phone frames of the main folder (read only).

A move of the log is (run folder, move name): the reference is the fresh capture the commander sent with (cdN.ref.raw or mN.ref.png), the live captures
are the drag-gate-*.raw files that the log names for that send. Nothing here touches a device; the cell reader runs on the frames (phone/autospin.js --check).
"""
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
import special_cells


def main_shots():
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in found if (c / 'gods-night' / 'b').is_dir()), None)


SHOTS = main_shots()
REVIEW = Path(os.environ.get('TOS_REVIEW') or SHOTS.parent / 'datasets' / 'review') if SHOTS else None   # TOS_REVIEW: a copy of the saved answers (the second machine, issue #176)


def raw_frame(path):
    return cv2.cvtColor(np.frombuffer(Path(path).read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)


def frame_of(path):
    path = Path(path)
    return raw_frame(path) if path.suffix == '.raw' else cv2.imread(str(path))


def route_of(plan_text):
    m = re.search(r'^\[TOS\] PATH=(.*)$', plan_text, re.M)
    return [tuple(map(int, p.split(','))) for p in m[1].split()]


def use_main_classifier():
    """The cell classifier lives in the main folder (a builder worktree has none)."""
    os.environ['TOS_CELLS_DATA'] = str(SHOTS.parent / 'datasets' / 'cells')
    real = special_cells._REAL_INSPECT
    special_cells.inspect = lambda frame, timeout=120, detail=False: real(frame, timeout=max(timeout, 120), detail=detail)


def gate(run, move, ref, lives=(), plan=None, **kw):
    """Run PreTouch preflight on REF and veto on each of LIVES. Returns (first, [vetoes], pre): a result is 'ok' or the text of the refusal."""
    run = SHOTS / run
    plan_text = (run / (plan or f'{move}.plan')).read_text(encoding='utf-8', errors='replace')
    route = route_of(plan_text)

    def attempt(call):
        try:
            call()
            return 'ok'
        except special_cells.Refused as refused:
            return str(refused)
    with tempfile.TemporaryDirectory() as tmp:
        ref_path = run / ref
        if ref_path.suffix != '.raw':
            ref_path = Path(tmp) / 'ref.raw'
            ref_path.write_bytes(cv2.cvtColor(frame_of(run / ref), cv2.COLOR_BGR2RGB).tobytes())
        pre = special_cells.PreTouch(ref_path, review=REVIEW, inspector=special_cells.inspect, badger=special_cells.badges_of, route=route, plan_text=plan_text, **kw)
        first = attempt(pre.preflight)
        return first, [attempt(lambda live=live: pre.veto(frame_of(run / live))) for live in lives], pre


def paint_out_sparks(frame, cell):
    """A copy of FRAME with every red spark pixel around CELL painted dark (the END mark is gone, the GO tag stays)."""
    out = frame.copy()
    x, y = cell
    top, left = 620 + 90*y - 40, max(0, 90*x - 40)
    patch = out[top:top + 170, left:90*x + 130]
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    patch[((hsv[..., 0] <= 8) | (hsv[..., 0] >= 170)) & (hsv[..., 1] >= 110)] = (20, 20, 20)
    return out
