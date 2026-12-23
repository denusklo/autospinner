"""Work order 85, review round 2: the kind race_badge on REAL frames of the states that must still refuse (review 85, brief point 2, finding M3).

Every assertion names the exact cell and the exact refusal. The expected colours are the commander's checked rows (`arena-1214/cmd/NAME.board`, a file that the commander
wrote and checked against the screen), never a list built from the output of the code under test. The frames are the recordings of 2026-12-14 in the main folder
(`phone/screenshots`, read only; TOS_SHOTS wins); the test file is skipped when they are not there. The reader is the node reader of autospin.js (`--turn-frame --dry
--inspect-cells --cell-rgb`) on the frame enlarged by nearest neighbour, the way the gates run it.
"""
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import badge_kind
import special_cells


def shots():
    env = os.environ.get('TOS_SHOTS')
    candidates = [Path(env)] if env else []
    candidates += [ROOT / 'phone/screenshots']
    done = sp.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        candidates.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    return next((c for c in candidates if (c / 'arena-1214' / 'cmd').is_dir()), None)


SHOTS = shots()
LETTER = dict(Water='w', Fire='f', Wood='g', Light='l', Dark='d', Heart='h')
_REAL_INSPECT = special_cells.inspect


def patient_inspect(frame, timeout=120, detail=False):
    return _REAL_INSPECT(frame, timeout=timeout, detail=detail)


def setUpModule():
    special_cells.inspect = patient_inspect


def tearDownModule():
    special_cells.inspect = _REAL_INSPECT


def raw_frame(path):
    return cv2.cvtColor(np.frombuffer(Path(path).read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)


def png_frame(path):
    return cv2.resize(cv2.imread(str(path)), (540, 1170), interpolation=cv2.INTER_AREA)


def read(frame):
    """(text, badge_kind.Badges, labels) of the node reader for a 540x1170 frame; labels = the 30 labels of CELL_RGB or ORDINARY_CELLS (None when the reader stopped before)."""
    image = cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST)
    done = sp.run(['node', str(ROOT / 'phone/autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb'],
                  input=cv2.cvtColor(image, cv2.COLOR_BGR2RGBA).tobytes(), stdout=sp.PIPE, stderr=sp.STDOUT, cwd=ROOT, timeout=120)
    text = done.stdout.decode()
    labels = None
    for pattern in ('CELL_RGB=', 'ORDINARY_CELLS='):
        if pattern in text:
            raw = text.split(pattern)[1].split()[0].split(',')
            labels = [e.split(':')[0] for e in raw]
            break
    return text, badge_kind.parse(text), labels


def rows_of(name):
    path = SHOTS / 'arena-1214' / 'cmd' / f'{name}.board'
    rows = [l.split() for l in path.read_text().splitlines() if l.strip()]
    return {(x, y): rows[y][x] for y in range(5) for x in range(6)}


def preflight(frame, plan_text=''):
    with tempfile.TemporaryDirectory() as tmp:
        ref = Path(tmp) / 'ref.raw'
        ref.write_bytes(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes())
        pre = special_cells.PreTouch(ref, review=Path(tmp) / 'review', inspector=patient_inspect, badger=special_cells.badges_of, plan_text=plan_text)
        pre.preflight()
        return pre


@unittest.skipIf(SHOTS is None, 'the recordings of 2026-12-14 (phone/screenshots/arena-1214) are not on this machine')
class RealFrames(unittest.TestCase):
    def cmd(self, name, suffix='.ref.raw'):
        return raw_frame(SHOTS / 'arena-1214' / 'cmd' / (name + suffix))

    def marked_board(self, name, marked):
        """The reader on a recorded planning frame: the cells in MARKED are not accepted and keep a flagged or refused label; every other cell is accepted and equals the commander's row."""
        text, badges, labels = read(self.cmd(name))
        rows = rows_of(name)
        self.assertIn('ABORT=unknown-or-special', text, name)
        for cell, label in marked.items():
            self.assertNotIn(cell, badges.accepted, f'{name} {cell}')
            self.assertEqual(labels[cell[1] * 6 + cell[0]], label, f'{name} {cell}')
        self.assertEqual(badges.accepted, {c: LETTER_OF_ROW for c, LETTER_OF_ROW in ((c, rows[c]) for c in rows) if c not in marked}, name)
        return text, badges, labels

    # ---- sticky glow (review H1): the four sticky cells of two waves
    def test_sticky_cells_of_wave_5_are_not_plain_runes(self):
        for name, cells in (('b4w5', {(0, 2): 'Water^', (3, 3): 'Water^'}), ('b5w5', {(2, 1): 'Water^', (3, 3): 'Water^'})):
            with self.subTest(name):
                self.marked_board(name, cells)

    def test_the_gate_refuses_a_sticky_board_and_names_the_cells(self):
        for name, cells in (('b4w5', ((0, 2), (3, 3))), ('b5w5', ((2, 1), (3, 3)))):
            with self.subTest(name):
                with self.assertRaises(special_cells.Refused) as caught:
                    preflight(self.cmd(name))
                for x, y in cells:
                    self.assertIn(f'{x},{y}:Water^', str(caught.exception))

    # ---- shock (review M1): the shocked Light of wave 4 and the shocked Dark of wave 2, in several phases
    def test_shocked_cells_stay_flagged_or_refused(self):
        self.marked_board('b1w4', {(5, 0): 'Water^'})
        self.marked_board('b1w4b', {(5, 0): 'Water^'})
        _, badges, labels = read(self.cmd('b2w2'))   # no .board file of this frame: the shocked Dark at 3,4 only
        self.assertNotIn((3, 4), badges.accepted)
        self.assertEqual(labels[4 * 6 + 3], 'Water^')
        text, badges, labels = read(self.cmd('b1w4c'))   # another phase: the ring is seen, the glow is outside what a clean badge rune shows
        self.assertNotIn((5, 0), badges.accepted)
        self.assertEqual(labels[5], 'Badge?Water/Light')
        self.assertIn('glow or overlay', badges.refused[(5, 0)][1])

    def test_the_gate_capture_with_the_vote_0_673_is_not_a_plain_water_rune(self):
        text, badges, labels = read(raw_frame(SHOTS / 'arena-1214' / 'cmd' / 'drag-gate-1797187428373856700.raw'))
        self.assertNotIn((5, 0), badges.accepted)
        self.assertEqual(labels[5], 'Water^')

    def test_video_phases_of_the_shocked_cell_are_never_accepted(self):
        """Every 30th frame of the first 360 of the two recordings (lossy frames, the board at rest or not): the shocked cell is never accepted with ANY colour."""
        for name, cell in (('b1w4c', (5, 0)), ('b2w2', (3, 4))):
            video = SHOTS / 'arena-1214' / 'cmd' / f'{name}.mp4'
            if not video.is_file():
                continue
            cap = cv2.VideoCapture(str(video))
            seen = 0
            for k in range(0, 360, 30):
                cap.set(cv2.CAP_PROP_POS_FRAMES, k)
                ok, frame = cap.read()
                if not ok:
                    continue
                frame = cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] != (1170, 540) else frame
                _, badges, _ = read(frame)
                seen += 1
                with self.subTest(video=name, frame=k):
                    self.assertNotIn(cell, badges.accepted)
            self.assertGreaterEqual(seen, 8, name)

    # ---- GO and END (review M2)
    GO_END = {'b2w5': ((1, 0), (4, 4)), 'b3w1': ((3, 3), (1, 4)), 'b4w2': ((3, 4), (5, 1)), 'b5w2': ((3, 0), (2, 1))}   # (GO cell, END cell), read from the pictures

    def test_go_and_end_cells_are_refused_by_the_reader_without_marks_py(self):
        for name, (go, end) in self.GO_END.items():
            with self.subTest(name):
                text, badges, labels = read(self.cmd(name))
                self.assertNotIn(go, badges.accepted)
                self.assertNotIn(end, badges.accepted)
                self.assertTrue(labels[go[1] * 6 + go[0]].endswith(('+', '^')) or labels[go[1] * 6 + go[0]].startswith('Badge?'), labels[go[1] * 6 + go[0]])
                self.assertTrue(labels[end[1] * 6 + end[0]].startswith('Badge?'), labels[end[1] * 6 + end[0]])
                self.assertIn('END mark', badges.refused[end][1])
                self.assertEqual(len(badges.accepted), 28)
                rows = rows_of(name)
                self.assertEqual(badges.accepted, {c: rows[c] for c in rows if c not in (go, end)})

    def test_the_gate_refuses_a_go_end_board_with_the_plain_plan_of_the_solver(self):
        for name in self.GO_END:
            with self.subTest(name):
                with self.assertRaises(special_cells.Refused):
                    preflight(self.cmd(name))

    def test_the_skull_and_the_go_tag_of_the_saved_fixture(self):
        image = cv2.imread(str(HERE / 'fixtures/marks/w4t-board.png'))
        frame = np.full((1170, 540, 3), (24, 30, 40), np.uint8)
        frame[620:1070] = image
        text, badges, labels = read(frame)
        self.assertNotIn((5, 1), badges.accepted)   # the Pandora skull
        self.assertNotIn((5, 3), badges.accepted)   # the GO tag
        self.assertEqual(labels[1 * 6 + 5], 'Dark+')
        self.assertEqual(labels[3 * 6 + 5], 'Wood+')

    # ---- boards that stop before any cell is read, fog, boards in motion
    def test_plates_stop_before_any_cell_is_read(self):
        for name in ('b1w1', 'b4w1', 'b5w1'):
            with self.subTest(name):
                text, badges, _ = read(self.cmd(name))
                self.assertIn('ABORT=puzzle_outline', text)
                self.assertEqual(badges.accepted, {})

    def test_selection_prompt_frames_stop(self):
        base = SHOTS / 'preset-run' / 's3' / 'shido'
        for name in ('04-before', '05-before', '06-before'):
            if not (base / f'{name}.png').is_file():
                continue
            with self.subTest(name):
                text, badges, _ = read(png_frame(base / f'{name}.png'))
                self.assertIn('ABORT=puzzle_outline_uncertain', text)
                self.assertEqual(badges.accepted, {})

    def test_the_fog_row_is_not_accepted(self):
        path = SHOTS / 'sat-1212' / 'relic' / 'cmd-kill-before.png'
        if not path.is_file():
            self.skipTest('frame missing')
        text, badges, labels = read(png_frame(path))
        self.assertIn('ABORT=unknown-or-special 0,2:Fog', text)   # work order 116: fog has its own label (before: `Dark+`)
        for x in range(6):
            self.assertNotIn((x, 2), badges.accepted)

    def test_frames_of_a_board_in_motion_stop(self):
        for gate in ('1797185674931929000', '1797186684117833000', '1797187031114760700'):
            with self.subTest(gate):
                text, badges, _ = read(raw_frame(SHOTS / 'arena-1214' / 'cmd' / f'drag-gate-{gate}.post.raw'))
                self.assertIn('ABORT=unknown-or-special', text)

    # ---- the clean boards (no regression of the colour)
    def test_clean_boards_are_read_cell_by_cell_like_the_commander_rows(self):
        for name in ('b1w2', 'b2w1', 'b3w2', 'b4w3', 'b5w4'):
            with self.subTest(name):
                text, badges, labels = read(self.cmd(name))
                self.assertNotIn('ABORT', text)
                self.assertEqual(badges.accepted, rows_of(name))


if __name__ == '__main__':
    unittest.main()
