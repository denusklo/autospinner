"""Work order 122: the table of gate_area.py proven on the code. No recordings, no device.

The check of the live frame may use the answer for the planning frame only when it reads nothing outside gate_area.READ. Two proofs, on boards with every state that the tools know:
  node     track_reads.js notes every byte that phone/autospin.js asks of its input.
  Python   the rows outside the table get other pixels. Every function of the readers runs under a profiler that notes ALL its local values and its result at its end: they must be the same. So a check
           that only LOOKS at a row outside is found, also when its answer does not change.
"""
from hashlib import sha1
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402
import cv2  # noqa: E402
import gate_area  # noqa: E402
import marks  # noqa: E402
import nodepool  # noqa: E402
import numpy as np  # noqa: E402
import special_cells  # noqa: E402
import state_kinds  # noqa: E402
import turn  # noqa: E402

TOOLS, PHONE = seam.SCRIPTS / 'fixtures', seam.ROOT / 'phone' / 'tools' / 'fixtures'
BOARDS = dict(
    plain=TOOLS / 'turn-plain.png', go_end=PHONE / 'goend-108' / 'free-b28-a.png', go_end_badges=PHONE / 'goend-108' / 'arena-c5w2-a.png', badges=PHONE / 'badge-runes' / 'boards' / 's2-c2.png',
    enhanced=TOOLS / 'kinds-62' / 'w4-board.png', shields=TOOLS / 'kinds-62' / 'w6-board.png', skulls=TOOLS / 'marks' / 'w5-board.png', noentry=TOOLS / 'marks' / 'v2-board.png', frozen=TOOLS / 'wo117' / 'frozen-board.png',
    brackets=PHONE / 'judge-boards' / 'brackets-w1.png', iced=PHONE / 'judge-boards' / 'iced-fz01.png', locks=PHONE / 'judge-boards' / 'lock-v1.png', sticky=PHONE / 'judge-boards' / 'relic-139.png',
    outline=TOOLS / 'wo90' / 'outline' / 'b10w1.png', shocked=TOOLS / 'wo90' / 'shocked' / 'a15b1w3.png')
WATCHED = {'marks', 'special_cells', 'state_kinds', 'symbol_runes', 'enhanced', 'overlay_read', 'badge_kind', 'marked_board', 'shock_colour', 'selection_prompt', 'train_cell_classifier', 'rune_data', 'known_states'}
KEYS = {('_frame_key', None), ('badges_of', 'key'), ('fingerprint', None)}   # the name of a frame in a memory: a hash of the whole picture, no reading
READ, BUOY = slice(*gate_area.READ), slice(*gate_area.BUOY)


def picture(name):
    """The 540x1170 frame of a fixture (a board alone gets a grey screen)."""
    image = cv2.imread(str(BOARDS[name]))
    if image.shape[0] == 450:
        image, board = np.full((1170, 540, 3), 45, np.uint8), image
        image[620:1070] = board
    return image


def outside(frame, kind, keep_buoy=True):
    """FRAME with another picture in every row outside the table."""
    noise = np.random.default_rng(7).integers(0, 256, frame.shape, np.uint8)
    out = {'black': np.zeros_like(frame), 'white': np.full_like(frame, 255), 'noise': noise, 'the board above and below': np.roll(frame, 450, axis=0)}[kind].copy()
    out[READ] = frame[READ]
    if keep_buoy:
        out[BUOY] = frame[BUOY]
    return out


def short(value, depth=0):
    """A value as a text that shows no pixel outside the table: a whole frame counts with the rows of READ only. What a function takes out of a frame (a row, a crop, a mean) counts whole."""
    if isinstance(value, np.ndarray):
        if value.shape[:1] == (1170,):
            value = value[READ]
        elif value.shape[:1] == (2340,):
            value = value[2 * 620:2 * 1070]   # the board: the rows at the edge of READ are mixed with their neighbours when a frame is made larger
        return f'{value.shape}{sha1(np.ascontiguousarray(value)).hexdigest()}'
    if isinstance(value, (bytes, bytearray)):
        if len(value) in (540 * 1170 * 3, 1080 * 2340 * 4):
            return short(np.frombuffer(value, np.uint8).reshape((1170, -1) if len(value) == 540 * 1170 * 3 else (2340, -1)))
        return sha1(value).hexdigest()
    if value is None or isinstance(value, (bool, int, float, str, np.generic)):
        return repr(value)
    if depth < 5 and isinstance(value, dict):
        return '{' + ','.join(sorted(short(k, depth + 1) + ':' + short(v, depth + 1) for k, v in value.items())) + '}'
    if depth < 5 and isinstance(value, (set, frozenset)):
        return 'set' + ','.join(sorted(short(v, depth + 1) for v in value))
    if depth < 5 and isinstance(value, (list, tuple)):
        return '[' + ','.join(short(v, depth + 1) for v in value) + ']'
    if isinstance(value, marks.Marks):
        return short(vars(value), depth + 1)
    return type(value).__name__


def traced(call, leave_out=()):
    """[(function, its local values and its result)] of every function of the readers that CALL runs; the last entry is the answer of CALL."""
    notes = []

    def hook(frame, event, result):
        code = frame.f_code
        if event != 'return' or Path(code.co_filename).stem not in WATCHED or (code.co_name, None) in KEYS or code.co_name in leave_out:
            return
        local = {k: v for k, v in frame.f_locals.items() if (code.co_name, k) not in KEYS and not k.startswith('.')}
        notes.append((f'{Path(code.co_filename).stem}.{code.co_name}', {k: short(v) for k, v in local.items()}, short(result)))
    sys.setprofile(hook)
    try:
        try:
            answer = call()
        except (special_cells.Refused, turn.Stop) as error:
            answer = f'{type(error).__name__}: {error}'
    finally:
        sys.setprofile(None)
    return notes + [('answer', {}, short(answer))]


def first_difference(a, b):
    for x, y in zip(a, b):
        if x != y:
            return x[0], sorted(k for k in {*x[1], *y[1]} if x[1].get(k) != y[1].get(k)) or 'its result'
    return None if len(a) == len(b) else ('another number of calls', len(a), len(b))


def readers(folder, planning, live, letters, route=None):
    """The parts of PreTouch.veto on LIVE, each by itself: one that refuses does not hide the next. With the ROUTE of a real plan the preflight on PLANNING and the whole veto run first, as in drag.py."""
    path = folder / 'ref.png'
    path.write_bytes(cv2.imencode('.png', planning)[1].tobytes())
    found = marks.analyse(planning)
    cells = route or ([found.go, found.end] if found.go and found.end else [(0, 0), (1, 0)])
    pre = special_cells.PreTouch(path, route=cells, plan_text='\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(letters[6 * y:6 * y + 6]) for y in range(5)))
    calls = ([pre.preflight, lambda: pre.veto(live)] if route else []) + [
        lambda: pre._buoy(live), lambda: pre._board_state(live), lambda: pre.inspector(live), lambda: pre.known_marks(live, pre.inspector(live) or []), lambda: special_cells.badges_of(live),
        lambda: turn.enhanced_marks(live)[0], lambda: marks.analyse(live), lambda: state_kinds.recognise(live), lambda: marks.find_shocked(live), lambda: marks.find_overlays(live), lambda: pre._symbol_boards(live, set()),
        lambda: [special_cells.crop_png(special_cells.upscale(live), x, y) for y in range(5) for x in range(6)]]
    out = []

    def all_of_them():
        for call in calls:
            try:
                out.append(call())
            except (special_cells.Refused, turn.Stop) as error:
                out.append(str(error))
        return out
    return all_of_them


def differences(folder, planning, letters, route=None):
    """(number of traced calls, the first difference or None) of the readers between PLANNING itself and PLANNING with noise in every row outside the table."""
    readers(folder, planning, planning, letters, route)()   # fills the caches of the modules
    base = traced(readers(folder, planning, planning, letters, route))
    here = lambda notes: [n for n in notes[:-1] if n[0] not in ('marks.find_buoy', 'special_cells._buoy')]   # noqa: E731  the check that runs on every live frame: its rows have their own test
    other = outside(planning, 'noise', keep_buoy=route is not None)   # with a buoy mark the whole veto stops at that check
    return len(base), first_difference(here(base), here(traced(readers(folder, planning, other, letters, route))))


class Area(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pool = nodepool.Pool()
        real = subprocess.run
        cls.patches = [patch.object(subprocess, 'run', lambda cmd, *a, **k: cls.pool.run(cmd, *a, **k) if nodepool.is_autospin(cmd) else real(cmd, *a, **k))]
        import known_states
        cls.patches.append(patch.object(known_states, 'REVIEW', Path(cls.tmp.name) / 'review'))
        for p in cls.patches:
            p.start()

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()
        cls.pool.close()
        cls.tmp.cleanup()

    def nothing_outside(self, name):
        count, first = differences(Path(self.tmp.name), picture(name), [*turn.NAMES.values()] * 5)
        self.assertGreater(count, 300)
        self.assertIsNone(first)

    def test_the_mark_of_a_portrait_start(self):
        planning = picture('plain')
        look = lambda frame: traced(lambda: (marks.find_buoy(frame), marks.buoy_dimmed(frame)))   # noqa: E731
        for kind in ('black', 'white', 'noise', 'the board above and below'):
            self.assertIsNone(first_difference(look(planning), look(outside(planning, kind))), kind)
        self.assertEqual(first_difference(look(planning), look(outside(planning, 'noise', keep_buoy=False)))[0], 'marks.find_buoy')

    def test_the_tracer_finds_a_check_that_reads_outside(self):
        """One row above or below the table, in each way that a check could read it. The answer of the check is the same: the tracer still says where."""
        planning = picture('plain')
        real = marks.find_bloodbath
        for row in (gate_area.READ[0] - 1, gate_area.READ[1], 100, 1169):
            source = f'def find_bloodbath(frame):\n    level = float(frame[{row}].mean())\n    return real(frame) and level >= 0\n'
            space = dict(real=real)
            exec(compile(source, marks.__file__, 'exec'), space)
            with patch.object(marks, 'find_bloodbath', space['find_bloodbath']):
                notes = [traced(lambda: marks.find_bloodbath(frame)) for frame in (planning, outside(planning, 'noise'))]   # noqa: B023
                self.assertEqual(notes[0][-1], notes[1][-1])
                self.assertEqual(first_difference(*notes), ('marks.find_bloodbath', ['level']), row)

    def test_the_cell_reader_in_node(self):
        rows = []
        for name in BOARDS:
            for option in ([], ['--outline-ignored']):
                done = subprocess.run(['node', '-r', str(HERE / 'track_reads.js'), str(turn.PHONE / 'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb', *option],
                                      input=turn.frame_input(picture(name)), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                said = re.search(rb'^READS (\d+) (\d+) (\d+) (\d+) (\d+) (\S+)\r?$', done.stderr, re.M)
                self.assertEqual((done.returncode, said and said[6]), (0, b'-'), (name, done.stderr[-300:]))
                rows.append((int(said[1]) // 2, int(said[2]) // 2))
        self.assertGreaterEqual(min(r[0] for r in rows), gate_area.READ[0])
        self.assertLess(max(r[1] for r in rows), gate_area.READ[1])
        self.assertEqual(min(r[0] for r in rows), 615)   # the number of the table

    def test_the_rows_of_the_table(self):
        frame = picture('plain')
        for row, equal in ((gate_area.READ[0] - 1, True), (gate_area.READ[0], False), (gate_area.READ[1] - 1, False), (gate_area.READ[1], True), (600, True), (900, False)):
            other = frame.copy()
            other[row, 539, 2] ^= 1
            self.assertEqual(gate_area.same(frame, other), equal, row)
        self.assertFalse(gate_area.same(frame, frame[:1100]))


for _name in BOARDS:   # one test for each board: the runner can share them out
    setattr(Area, f'test_the_python_readers_see_nothing_outside_{_name}', lambda self, name=_name: self.nothing_outside(name))


if __name__ == '__main__':
    unittest.main()
