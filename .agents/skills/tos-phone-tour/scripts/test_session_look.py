"""Work order 139 (issue #89): session_look.py on small crops of the repository, typed log lines and files of a few bytes. No recording, no device (skipped without the recordings: none).
The typed lines have the form of spin.sh, drag.py and status.py on 2026-12-24; the session folders of the app come from bridge/test_session_report.py."""
import contextlib
from datetime import datetime
import io
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(HERE), str(ROOT / 'bridge')]
import drag  # noqa: E402, F401  (loaded here, so that no test loads a tool while it forbids programs)
import enemy  # noqa: E402, F401
import helptext  # noqa: E402
import marks  # noqa: E402
import session_look  # noqa: E402
import status  # noqa: E402, F401
import test_session_report as app  # noqa: E402

RAW_BYTES = 540 * 1170 * 3
GALLERY = cv2.imread(str(HERE / 'fixtures/turn-plain.png'))                               # 30 plain runes, no three in a line: ldwhlf hwfwll ldwfgw wghldd wllhfl
GOEND = cv2.imread(str(ROOT / 'phone/tools/fixtures/goend-108/free-b28-a.png'))           # the free stage, team 1-28: GO 0,0 and END 5,4 on enhanced Hearts
# The board at the release of a made-up plan: column 0 has three Dark runes at the bottom. They dissolve, the two Water runes above them fall, and what is left is the gallery without three cells.
RELEASE = ('Water,Dark,Water,Heart,Light,Fire', 'Water,Water,Fire,Water,Light,Light', 'Dark,Dark,Water,Fire,Wood,Water', 'Dark,Wood,Heart,Light,Dark,Dark', 'Dark,Light,Light,Heart,Fire,Light')
PATH = '2,1 2,0 1,0 1,1 1,2 1,3 2,3 3,3 3,4 4,4 4,3 5,3'                                 # 11 moves (dmg-1218, n2)
# The 22 recorded names of review 139, row H1 (gods-night/b, arena-t1, relic-run, story-1217): the plan file, the first cell and the number of moves, then each run: the reference picture, the exit code of
# drag.py, and for a run that touched the board the number of its pictures. The first run was refused and the newest one touched the board, and `move NAME` said `no move was sent` for all of them.
RECORDED = '''m37.plan 4,3 45 m37.ref.png:1 c37.ref.raw:0:10
m41.plan 0,0 1 m41.ref.png:1 c41.ref.raw:0:10
m44.plan 0,0 1 m44.ref.png:1 c44.ref.raw:1 c44.ref.raw:1 c44.ref.raw:0:6
m90.plan 4,4 65 m90.ref.png:1 cd90.ref.raw:1 cd90b.ref.raw:0:12
m150.plan 4,4 65 cd150.ref.raw:1 cd150.ref.raw:1 cd150.ref.raw:1 cd150.ref.raw:1 cd150.ref.raw:0:15
m158.plan 1,3 95 m158.ref.png:1 cd158.ref.raw:3:15
m170.plan 4,4 65 cd170.ref.raw:1 cd170.ref.raw:1 cd170.ref.raw:0:13
m210.plan 4,4 65 cd210.ref.raw:1 cd210.ref.raw:0:12
m312.plan 0,1 60 m312.ref.png:1 cd312.ref.raw:3:32
m355.plan 2,4 87 m355.ref.png:1 cd355.ref.raw:3:16
m368.plan 1,4 97 m368.ref.png:1 cd368.ref.raw:0:10
m377.plan 5,0 94 m377.ref.png:1 cd377.ref.raw:3:11
m390.plan 2,1 48 m390.ref.png:1 cd390.ref.raw:3:12
m399.plan 3,4 29 m399.ref.png:1 cd399.ref.raw:3:14
m400.plan 3,0 44 m400.ref.png:1 cd400.ref.raw:0:11
t11.log 5,4 26 t11.ref.raw:1 bB.ref.raw:3:5
f1.log 4,2 30 f1.ref.raw:1 f1c.ref.raw:3:12
w2plan.log 0,2 46 w2ref.png:1 w2ref.png:1 w2ref.png:1 w2ref.png:1 w2ref.png:0:15
w4plan.log 3,4 31 w4ref.png:1 w4ref.png:0:15
w7plan.log 5,0 19 w7ref.png:1 w7ref.png:1 w7ref.png:0:10
w8plan.log 3,3 34 w8ref.png:1 w8ref.png:0:15
tT.plan 1,4 8 t1.ref.png:1 t2.ref.png:0:8'''.split('\n')


def run(*args):
    """(exit code, stdout, stderr) of the command in this process."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = session_look.main([str(a) for a in args])
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue(), err.getvalue()


def frame(board=None, bars=None):
    out = np.full((1170, 540, 3), 45, np.uint8)
    if board is not None:
        out[620:1070] = board
    if bars:
        out[424:458, 88:456] = cv2.imread(str(HERE / f'fixtures/wo117/bars-{bars}.png'))
    return out


def raw(image):
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()


def png(image, scale=1):
    return cv2.imencode('.png', image.repeat(scale, 0).repeat(scale, 1))[1].tobytes()


def shot(n):
    """(bytes, ID) of a whole raw capture for a session of the app."""
    return bytes([n]) * RAW_BYTES, f'f{n}'


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def file(self, name, data):
        path = self.tmp / name
        path.write_bytes(data)
        return path

    def no_answer(self, args, *words):
        """Exit 2, the reason on stderr, and not one word on stdout."""
        code, out, err = run(*args)
        self.assertEqual((code, out), (2, ''), args)
        for word in words:
            self.assertIn(word, err)
        self.assertNotIn('fault', err)


class Rows(Folder):
    """Step 1.3 of the session plan (A1.6)."""

    def setUp(self):
        super().setUp()
        self.image = np.random.default_rng(139).integers(60, 200, (1170, 540, 3), np.uint8)
        self.a = self.file('a.raw', self.image.tobytes())

    def other(self, rows, by=10):
        image = self.image.copy()
        image[rows, 7, 1] += by
        return self.file('b.raw', image.tobytes())

    def test_the_first_line_is_the_one_of_the_plan(self):
        self.assertEqual(run('rows', self.a, self.other(slice(101, 598))),
                         (0, 'rows that differ: 497 first 101 last 597\nbar of the app, rows 1072 to 1169: equal\nboard, rows 620 to 1069: equal\n', ''))

    def test_the_noise_of_the_recorder_is_no_difference(self):
        self.assertEqual(run('rows', self.a, self.other(500, by=3))[:2], (0, 'rows that differ: 0 first - last -\nbar of the app, rows 1072 to 1169: equal\nboard, rows 620 to 1069: equal\n'))
        self.assertTrue(run('rows', self.a, self.other(500, by=4))[1].startswith('rows that differ: 1 first 500 last 500\n'))

    def test_the_words_for_the_bar_and_for_the_board(self):
        for row, bar, board in ((619, 0, 0), (620, 0, 1), (1069, 0, 1), (1070, 0, 0), (1071, 0, 0), (1072, 1, 0), (1169, 1, 0)):
            code, out, _ = run('rows', self.a, self.other(row))
            found = f'1 DIFFER, first {row} last {row}. '
            with self.subTest(row):
                self.assertEqual(code, int(bar or board))
                self.assertEqual(f'bar of the app, rows 1072 to 1169: {found}STOP (step A1.6)\n' in out, bool(bar), out)
                self.assertEqual(f'board, rows 620 to 1069: {found}LOOK: ' in out, bool(board), out)

    def test_the_places_are_those_of_the_app(self):
        place = (ROOT / 'android/app/src/main/kotlin/dev/autospinner/client/ui/HiddenFrames.kt').read_text(encoding='utf-8')
        value = lambda name: int(re.search(rf'const val {name} = (\d+)', place)[1])   # noqa: E731
        for rows, top, height in ((session_look.BAR_ROWS, 'BAR_TOP', 'BAR_HEIGHT'), (session_look.BOARD_ROWS, 'BOARD_TOP', 'BOARD_HEIGHT')):
            self.assertEqual(rows, (value(top) // 2, (value(top) + value(height) - 1) // 2), top)

    def test_a_copy_is_no_second_capture(self):
        self.no_answer(('rows', self.a, self.a), 'are one file')
        code, out, _ = run('rows', self.a, self.file('copy.raw', self.a.read_bytes()))
        self.assertEqual(code, 1)
        self.assertIn('NOTE the two files hold the same picture', out)

    def test_two_pictures_of_the_app_prove_nothing_about_its_bar(self):
        """The bar could be in both. One of the two must come from drag.py, with the overlay closed."""
        for folder in ('one', 'two', 'run'):
            (self.tmp / folder).mkdir()
        (self.tmp / 'one/bridge.jsonl').write_text('{}\n', encoding='utf-8')
        (self.tmp / 'two/bridge.jsonl').write_text('{}\n', encoding='utf-8')
        a, b = self.a.read_bytes(), self.other(300).read_bytes()
        for first, second, code in (('one/t001.ref.raw', 'one/t002.ref.raw', 1), ('one/t001.ref.raw', 'two/t001.ref.raw', 1), ('one/t001.ref.raw', 'run/ref.raw', 0), ('run/ref.raw', 'two/t001.ref.raw', 0)):
            got, out, _ = run('rows', self.file(first, a), self.file(second, b))
            with self.subTest(second):
                self.assertEqual((got, 'NOTE both files are pictures of the app' in out), (code, bool(code)), out)

    def test_other_files(self):
        for name, data, words in (('x.png', png(frame(GALLERY)), 'a PNG of 540x1170'), ('n.png', png(frame(GALLERY), 2), 'a PNG of 1080x2340'), ('x.jpg', b'\xff\xd8\xff\xe0' + bytes(50), 'a JPEG'),
                                  ('x.log', b'text\n', 'a file of 5 bytes'), ('native.raw', bytes(16 + 1080 * 2340 * 4), 'a file of 10,108,816 bytes'), ('cut.raw', self.a.read_bytes()[:-1], 'a file of 1,895,399 bytes'),
                                  ('black.raw', bytes(RAW_BYTES), 'one flat colour')):
            with self.subTest(name):
                path = self.file(name, data)
                self.no_answer(('rows', self.a, path), str(path), words)
                self.no_answer(('rows', path, self.a), str(path), words)
        self.no_answer(('rows', self.a, self.tmp / 'no.raw'), 'no.raw: there is no such file')
        self.no_answer(('rows', self.a, self.tmp), 'a folder, not a file')


class Enemy(Folder):
    """Step 2.18, wave 5."""

    def test_the_bars_as_status_prints_them(self):
        for bars, text in (('two_a81', '81%+100%'), ('two_b100', '100%+100%'), ('one_b5', '5%'), ('alone_pair', '100%,100%'), ('video_a', '81%+100%'), (None, '?')):
            image = frame(bars=bars)
            for name, data in (('a.raw', raw(image)), *([('a.png', png(image)), ('native.png', png(image, 2))] if bars == 'two_a81' else [])):   # one picture in each form that the tool takes
                with self.subTest(bars=bars, name=name):
                    path = self.file(name, data)
                    self.assertEqual(run('hp', path), (0, f'{path} | enemy_hp={text}\n', ''))

    def test_one_line_for_each_capture_and_none_when_one_is_wrong(self):
        one, two = self.file('1.png', png(frame(bars='two_a81'))), self.file('2.png', png(frame(bars='one_b5')))
        self.assertEqual(run('hp', one, two)[1], f'{one} | enemy_hp=81%+100%\n{two} | enemy_hp=5%\n')
        self.no_answer(('hp', one, self.tmp / '3.png'), '3.png: there is no such file')


class Marks(Folder):
    """Step 2.24."""

    def test_the_values_of_the_typed_line_of_the_plan(self):
        image = frame(GOEND)
        path = self.file('s1.png', png(image, 2))
        name, why = marks.go_ring_colour(image, 0, 0)
        self.assertEqual((marks.find_go(image), marks.find_end(image), name, marks.base_colour(image, 0, 0, tag=True)), ((0, 0), (5, 4), 'Heart', None))   # what the typed line printed
        self.assertEqual(run('marks', path), (0, f'{path} | GO 0,0 | END 5,4 | ring Heart ({why}) | median ? | under GO Heart (ring)\n', ''))

    def test_the_colours_come_from_the_cell_of_the_go_tag(self):
        """The typed line read the cell 0,0 on every board."""
        image = frame(np.roll(GOEND, 90, axis=1))
        self.assertEqual(marks.find_go(image), (1, 0))
        code, out, _ = run('marks', self.file('s1.png', png(image)))
        self.assertEqual(code, 0)
        self.assertRegex(out, r' \| GO 1,0 \| END \S+ \| ring Heart \(ring: Heart ')
        image = frame(cv2.imread(str(ROOT / 'phone/tools/fixtures/goend-108/arena-c2w3-a.png')))   # GO on a Dark rune, and a Heart at 0,0
        self.assertEqual((marks.find_go(image), marks.base_colour(image, 0, 0, tag=True)), ((0, 4), 'Heart'))
        self.assertRegex(run('marks', self.file('s2.png', png(image)))[1], r' \| GO 0,4 \| .* \| median Dark \| under GO Dark \(median\)\n$')

    def test_no_value_at_all_without_a_go_tag(self):
        """Review 139, M2. marks.py: END is only looked for after a GO tag was found, so a false END cannot arise alone. The red lines of a usual board (arena-1217/b1/w1d.png) and of the cards in the backpack
        (only the red pixels of the crop are in the fixture) look like the sparks of END: `marks` named an END cell on both."""
        for name, end in ((None, None), ('end-board', (2, 1)), ('end-cards', (1, 1))):
            image = frame(GALLERY if name is None else None)
            if name:   # 150 x 150 px around the middle of the cell
                x, y = 90 * end[0] - 30, 620 + 90 * end[1] - 30
                image[y:y + 150, x:x + 150] = cv2.imread(str(HERE / f'fixtures/wo139/{name}.png'))
            with self.subTest(name):
                self.assertIsNone(marks.find_go(image))
                if name:
                    self.assertEqual(marks.find_end(image), end)   # the reader alone names an END here
                path = self.file('s1.raw', raw(image))
                self.assertEqual(run('marks', path), (0, f'{path} | GO ? | END ? | ring ? | median ? | under GO ? (no GO tag was found)\n', ''))


class Captures(Folder):
    def test_other_files_for_hp_and_marks(self):
        whole = png(frame(GALLERY))
        for name, data, words in (('crop.png', png(np.zeros((960, 1080, 3), np.uint8)), 'a PNG of 1080x960'), ('wide.png', png(np.zeros((1080, 2340, 3), np.uint8)), 'a PNG of 2340x1080'), ('x.jpg', b'\xff\xd8\xff\xe0' + bytes(50), 'a JPEG'),
                                  ('x.log', b'text\n', 'a file of 5 bytes'), ('empty.png', b'', 'a file of 0 bytes'), ('short.raw', bytes(RAW_BYTES - 3), 'a file of 1,895,397 bytes'),
                                  ('cut.png', whole[:-200], 'the PNG is broken or not complete'), ('more.png', whole + b'x', 'the PNG is broken or not complete')):
            path = self.file(name, data)
            for command in ('hp', 'marks'):
                with self.subTest(name=name, command=command):
                    self.no_answer((command, path), str(path), words)
        for command in ('hp', 'marks'):
            self.no_answer((command, self.tmp / 'no.png'), 'no.png: there is no such file')
            self.assertEqual(run(command)[0], 2)


class SameShots(Folder):
    """Step 1.3, the record of the ten plans."""

    def setUp(self):
        super().setUp()
        self.service = app.Service(self.tmp / 'session')
        self.service.start()
        for n in (1, 2, 3):
            self.service.plan(f't00{n}', f'plan {n}', shot(n))

    def look(self):
        self.service.write()
        return run('same-shots', self.service.folder)

    def test_pictures_that_are_all_different_print_nothing(self):
        self.assertEqual(self.look(), (0, '', ''))

    def test_a_second_plan_on_one_picture_is_no_fault(self):
        self.service.plan('t004', 'plan 4', frame='f3')
        (self.service.folder / 't004.ref.raw').write_bytes(shot(3)[0])   # core.py gives the kept picture to the solver again, and spin_one.py saves it under the new name
        self.assertEqual(self.look(), (0, 't003.ref.raw = t004.ref.raw: ONE picture came, and the service planned on it again (Re-plan, or the second search of `fast`). No fault\n', ''))

    def test_a_picture_that_the_phone_sent_two_times(self):
        """The service refuses it before it saves it: the saved files are all different, and the typed line of the plan (sha256sum, uniq) prints nothing."""
        self.service.refuse('plan', 'old_frame', 'This session has seen the same picture before (`plan`): it is no new capture.', (shot(2)[0], 'f4'), device={})
        code, out, err = self.look()
        self.assertEqual(len({p.read_bytes() for p in self.service.folder.glob('t*.ref.raw')}), 3)
        self.assertEqual((code, err), (1, ''))
        self.assertRegex(out, r'^f2 \(10:00:\d\d plan\) = f4 \(10:00:\d\d plan, refused old_frame\): the phone sent ONE picture more than one time\n$')

    def test_a_phone_that_sends_only_one_picture(self):
        """The worst case of the step: each later plan is refused, so ONE picture is saved. That is not `nothing to compare`."""
        self.service = app.Service(self.tmp / 'stuck')
        self.service.start()
        self.service.plan('t001', 'plan 1', shot(1))
        for n in (2, 3):
            self.service.refuse('plan', 'old_frame', 'This session has seen the same picture before', (shot(1)[0], f'f{n}'), device={})
        code, out, err = self.look()
        self.assertEqual((code, out.count('\n'), err), (1, 1, ''))
        self.assertRegex(out, r'^f1 \(\S+ plan\) = f2 \(\S+ plan, refused old_frame\) = f3 \(\S+ plan, refused old_frame\): the phone sent ONE picture more than one time\n$')

    def test_two_plans_on_a_picture_that_came_two_times(self):
        """The service refuses the second one today. With a service that does not, both lines are faults."""
        self.service.plan('t004', 'plan 4', (shot(3)[0], 'f4'))
        code, out, err = self.look()
        self.assertEqual((code, err), (1, ''))
        self.assertRegex(out, r'^t003\.ref\.raw = t004\.ref\.raw: bridge\.jsonl has this picture 2 times\nf3 \(\S+ plan\) = f4 \(\S+ plan\): the phone sent ONE picture more than one time\n$')

    def test_a_screen_on_which_nothing_moves(self):
        """Work order 176: two captures of it are equal, and the second one has a newer time stamp. The service plans on both. One of them that comes again is the fault."""
        self.service.still = True
        self.service.plan('t004', 'plan 4', (shot(3)[0], 'f4'))
        self.assertEqual(self.look(), (0, 't003.ref.raw = t004.ref.raw: bridge.jsonl has this picture 2 times, each time with a newer time stamp: a screen on which nothing moved. No fault\n', ''))
        self.service.still = False
        self.service.refuse('plan', 'old_frame', 'The time stamp of this frame is not newer', (shot(3)[0], 'f5'), device={})
        code, out, err = self.look()
        self.assertEqual((code, err), (1, ''))
        self.assertRegex(out, r'^t003\.ref\.raw = t004\.ref\.raw: bridge\.jsonl has this picture 3 times\nf4 \(\S+ plan\) = f5 \(\S+ plan, refused old_frame\): the phone sent ONE picture more than one time\n$')

    def test_a_file_that_is_no_picture_of_this_session(self):
        """Review 139, L2: a cut, an empty or a foreign file is different from every other one, so the command printed nothing and had exit 0."""
        path = self.service.folder / 't003.ref.raw'
        for data, words in ((shot(3)[0][:1000], 'a file of 1,000 bytes, no whole picture (1,895,400 bytes)'), (b'', 'a file of 0 bytes, no whole picture'), (b'a text', 'a file of 6 bytes, no whole picture'),
                            (shot(9)[0], 'bridge.jsonl has no picture with these bytes. ')):
            with self.subTest(words):
                path.write_bytes(data)
                self.service.write()
                self.no_answer(('same-shots', self.service.folder), f'{path}: {words}')
        self.service.refuse('plan', 'old_frame', 'x', (shot(2)[0], 'f4'), device={})   # the fault that the step looks for is said here too
        self.service.write()
        self.no_answer(('same-shots', self.service.folder), 'And 1 pictures came more than one time')

    def test_a_line_that_cannot_be_read_is_no_pass(self):
        self.service.journal.append('{"time": ')
        self.assertEqual(self.look(), (1, 'bridge.jsonl line 5 cannot be read (no JSON): the check is not complete\n', ''))

    def test_other_folders(self):
        self.no_answer(('same-shots', self.tmp / 'no'), 'there is no such folder')
        self.no_answer(('same-shots', self.tmp), 'no bridge.jsonl in it')
        self.service.write()
        for n in (1, 2, 3):
            (self.service.folder / f't00{n}.ref.raw').unlink()
            if n > 1:   # one picture, or none
                self.no_answer(('same-shots', self.service.folder), f'it has {3 - n} saved pictures `tNNN.ref.raw`: there is nothing to compare')


class Session:
    """A run folder in the lines of spin.sh, drag.py and status.py."""

    def __init__(self, folder):
        self.folder, self.lines = folder, []
        folder.mkdir()

    def say(self, name, text):
        self.lines.append(f'2026-12-28T10:{len(self.lines) // 60:02d}:{len(self.lines) % 60:02d}+08:00 | {name} | {text}')

    def plan(self, file, rows=RELEASE, combos=7, more='', path=PATH):
        (self.folder / file).write_text(''.join(f'[TOS] {line}\n' for line in (
            *(f'BOARD_ROW{n}=Light,Dark,Water,Heart,Light,Fire' for n in range(5)), f'SOLVE ms=3811 engine=DoraSolver(beam=300) start=2,1 moves=11 first=4 firstAttr=3 combos={combos} chains=4 weight=41', f'PATH={path}',
            *(f'BOARD_AFTER_ROW{n}={row}' for n, row in enumerate(rows)), *([more] if more else []), 'DRY_RUN=1 (no touch sent)')), encoding='utf-8')

    def drag(self, ref, plan, code=0, message='Changed board remained stable; screen check passed.', samples=15, changed=True, taps='', launch='', picture=None, route=('2,1', 11)):
        """The lines of one guarded drag. PICTURE: the board of the last capture after the move; None: no such file. ROUTE: the first cell and the number of moves."""
        gate = f'drag-gate-{len(self.lines)}.raw'
        self.say(gate, f'{ref} | {plan} | animated=none | guard one drag from ({route[0].replace(",", ", ")}), {route[1]} moves')
        self.say(gate, f'capture_age_s=0.782000 | down_attempted={code != 1} | profile=fast-hold | profile_why=given by the caller | schedule=host | stream_exit=137 | observer=raw | '
                       f'samples={samples} changed={changed} stable_s=1.219000 | down_to_up_ms=2375.0{taps}{launch}')
        if code is not None:
            self.say(gate, f'exit={code} | {message}{f" LAUNCH{launch} (portrait glow picture test, not the tap stream; no retry by the tool)" if launch else ""} Inspect the phone. Never resend. screen_confirmed={code == 0}')
        if picture is not None:
            (self.folder / gate).with_suffix('.post.raw').write_bytes(raw(frame(picture)))
        return gate

    def spin(self, name='n2', code=0, status='changed=yes combos_seen=? combos_planned=7', spin_code='same', **drag):
        self.say(name, f'guarded spin --total-combos=max --no-final | {name}.log')
        self.plan(f'{name}.log')
        gate = self.drag(f'{name}.ref.raw', f'{name}.log', code, **drag)
        spin_code = code if spin_code == 'same' else spin_code
        if spin_code is not None:
            self.say(name, f'guarded spin exit {spin_code} | do not retry automatically')
        if spin_code == 0:   # spin.sh reads no STATUS after another exit code
            self.say(f'{name}.png', 'captured after guarded spin')
            self.say(name, f'STATUS wave_changed=no wave_seen=1 hp=90/100 (90%) enemy_hp=100% enemy_cd=1 board=ordinary screen=battle {status} defender=unknown')
        return (self.folder / gate).with_suffix('.post.raw')

    def stop(self, name, options, code):
        """A run of spin.sh that made no drag: a dry run, or a stop before the gate."""
        self.say(name, f'guarded spin {options} | {name}.log')
        self.say(name, f'guarded spin exit {code} | do not retry automatically')

    def refused(self, ref, plan, **more):
        return self.drag(ref, plan, 1, 'Refused before touch. GuardRefusal: The reason. No touch.', samples=0, changed=False, **more)

    def write(self):
        (self.folder / 'actions.log').write_text('\n'.join(self.lines) + '\n', encoding='utf-8')

    def look(self, name='n2'):
        """(exit code, {check: (word, text)}, stdout)."""
        self.write()
        code, out, err = run('move', self.folder, name)
        if err:
            raise AssertionError(err)
        return code, {line[:10].rstrip(): (line[11:19].rstrip(), line[20:]) for line in out.splitlines()[1:] if not line.startswith((' ', 'BOARD', 'NOT A PASS'))}, out


class Move(Folder):
    """The table "Checks on each guarded move"."""

    def setUp(self):
        super().setUp()
        self.session = Session(self.tmp / 'run')

    def test_a_move_as_planned(self):
        self.session.spin(picture=GALLERY)
        code, checks, out = self.session.look()
        self.assertEqual(code, 0)
        self.assertEqual(list(checks), ['exit', 'as planned', 'launched', 'combos'])
        self.assertEqual(checks['exit'], ('ok', 'exit=0, the board changed: yes (drag.py on 15 pictures: yes, STATUS: yes)'))
        self.assertEqual(checks['as planned'][0], '?')   # never `ok`: the last capture is a sign, no proof
        self.assertTrue(checks['as planned'][1].startswith('27 of the 27 runes that the plan leaves lie at their places on drag-gate-1.post.raw. All of them: a good sign, no proof.'), checks['as planned'])
        self.assertEqual(checks['launched'], ('-', 'no launch tap in this move'))
        self.assertEqual(checks['combos'], ('?', 'combos_seen=? combos_planned=7: not read'))
        self.assertTrue(out.startswith('MOVE n2, run 1 of 1 | spin.sh n2.log | 2026-12-28T10:00:00\n'))
        self.assertTrue(out.endswith('BOARD_AFTER_ROW, the board at the release:\n' + ''.join('  ' + ' '.join(f'{rune:<6}' for rune in row.split(',')).rstrip() + '\n' for row in RELEASE)
                                     + 'NOT A PASS: as planned ?, combos ?. Look at the screen\n'), out)

    def test_the_exit_code_against_the_board(self):
        """RESULT 1 for `?` too: nobody knows if the move landed, and a caller that reads the exit code only must not go on. Exit 3 is never `ok` (review 139, L4): a touch-down was tried, and nobody knows what
        it did, also when the board did not change."""
        for n, (code, samples, changed, status, word, result) in enumerate((
                (0, 15, True, 'yes', 'ok', 0), (0, 15, True, None, 'ok', 0), (0, 15, False, 'no', 'DIFFERS', 1), (0, 15, True, 'no', '?', 1), (0, 0, False, None, '?', 1), (0, 0, False, 'yes', 'ok', 0),
                (3, 15, True, None, 'DIFFERS', 1), (3, 15, False, None, '?', 1), (3, 0, False, None, '?', 1), (4, 15, True, None, 'STOP', 1), (5, 15, True, None, 'STOP', 1), (None, 15, True, None, '?', 1))):
            with self.subTest(code=code, samples=samples, changed=changed, status=status):
                self.session.spin(f'm{n}', code, status=f'{f"changed={status} " if status else ""}combos_seen=7 combos_planned=7', samples=samples, changed=changed, message='The reason.')
                got, checks, out = self.session.look(f'm{n}')
                self.assertEqual((checks['exit'][0], got), (word, result), checks)
                if code != 0:
                    self.assertIn('The reason.' if code in (4, 5) else 'Never send it again', checks['exit'][1])
                left = [*([] if word == 'ok' else [f'exit {word}']), *(['as planned ?'] if code in (0, 3) else []), *([] if code == 0 else ['combos ?'])]   # the last line names every word that is no pass
                self.assertEqual(out.splitlines()[-1], f'NOT A PASS: {", ".join(left)}. Look at the screen')

    def test_a_changed_wave_is_no_changed_board(self):
        """`wave_changed=yes` and `bar_changed=yes` stand in the same line as `changed=no`."""
        self.session.spin(status='bar_changed=yes changed=no combos_seen=? combos_planned=7', samples=0, changed=False)
        self.session.lines[-1] = self.session.lines[-1].replace('wave_changed=no', 'wave_changed=yes')
        self.assertEqual(self.session.look()[1]['exit'], ('DIFFERS', 'exit=0, the board changed: no (STATUS: no)'))

    def test_the_end_of_a_battle_is_named(self):
        self.session.spin(message='The move was played: VICTORY banner after the release. The board did not settle because the screen went on.')
        self.assertTrue(self.session.look()[1]['exit'][1].endswith('. The move was played: VICTORY banner after the release. The board did not settle because the screen went on.'))

    def test_two_exit_codes(self):
        self.session.spin(code=3, spin_code=1)
        code, checks, _ = self.session.look()
        self.assertEqual((code, checks['exit'][0]), (1, '?'))
        self.assertIn('drag.py says 3, spin.sh says 1', checks['exit'][1])

    def test_the_launches_against_the_banner(self):
        taps = ' | taps={}/{} slots=[1, 2, 6] points=[[90, 1090]] delay_ms=60 gap_ms=250 (after the UP, same stream)'
        for n, (sent, launch, word, words) in enumerate((
                ('3/3', ' launched=3/3 still_charged=[] charged_now=[]', '?', 'launched=3/3. banner=?: the banner must show 3 x 100兆 = 300兆, read it on the screen'),
                ('2/2', ' launched=1/2 still_charged=[2] charged_now=[1, 2]', 'DIFFERS', 'launched=1/2, still charged: slot 2. banner=?: the banner must show 1 x 100兆 = 100兆, read it on the screen'),
                ('2/2', ' launched=0/2 still_charged=[1, 2] charged_now=[1, 2, 6]', 'DIFFERS', 'launched=0/2, still charged: slot 1, 2. banner=?: the banner must show no launch, read it on the screen'),
                ('3/3', ' launched=2/3 still_charged=[] charged_now=[] unknown=[6]', '?', 'launched=2/3, and the portrait of slot 6 cannot be read. banner=?: count it on the screen, n x 100兆'),
                ('0/2', '', '?', 'launched=?/2 (0 taps were sent). banner=?: count it on the screen, n x 100兆'))):
            with self.subTest(launch):
                self.session.spin(f'l{n}', taps=taps.format(*sent.split('/')), launch=launch)
                code, checks, _ = self.session.look(f'l{n}')
                self.assertEqual((checks['launched'], code), ((word, words), int(word == 'DIFFERS')))

    def test_the_combos(self):
        for n, (status, word, words) in enumerate((
                ('combos_seen=7 combos_planned=7', 'ok', 'combos_seen=7 combos_planned=7'), ('combos_seen=9 combos_planned=7', 'DIFFERS', 'combos_seen=9 combos_planned=7: more, new runes that fall in add combos'),
                ('combos_seen=5 combos_planned=7', 'DIFFERS', 'combos_seen=5 combos_planned=7: fewer. The number is a lower bound'), ('combos_seen=12', 'DIFFERS', 'combos_seen=12 combos_planned=7: more'),
                ('combos_seen=7 combos_planned=8', '?', 'combos_seen=7 combos_planned=?: not read (the log of the move and STATUS name two numbers: 7, 8)'), ('', '?', 'combos_seen=? combos_planned=7: not read'))):
            with self.subTest(status):
                self.session.spin(f'c{n}', status=f'changed=yes {status}'.rstrip())
                got, text = self.session.look(f'c{n}')[1]['combos']
                self.assertEqual(got, word)
                self.assertTrue(text.startswith(words), text)

    def test_moves_that_nobody_sent(self):
        s = self.session
        s.stop('g1', '--dry', 0)
        s.stop('g2', '--combo-policy=auto', 1)
        s.spin('g3', 1, message='Refused before touch. GuardRefusal: Board comparison refused [(2, 3)].', samples=0, changed=False)
        s.say('g4', 'guarded spin --combo-policy=auto | g4.log')
        for name, word, words in (('g1', '-', 'exit=0, a dry run. No move was sent'), ('g2', '-', 'exit=1, it stopped before the touch. No move was sent'),
                                  ('g3', '-', 'exit=1, it stopped before the touch. No move was sent. Refused before touch. GuardRefusal: Board comparison refused [(2, 3)].'),
                                  ('g4', '?', 'exit=?, and drag.py wrote no line. Look at the phone')):
            with self.subTest(name):
                code, checks, out = s.look(name)
                self.assertEqual((code, list(checks), checks['exit'][0]), (int(word == '?'), ['exit'], word))
                self.assertTrue(checks['exit'][1].startswith(words), checks)
                self.assertEqual('NOT A PASS: exit ?. Look at the screen\n' in out, word == '?')

    # ---- a name with more than one run (review 139, H1)
    def test_the_22_recorded_names_of_the_review(self):
        """The usual flow of a typed plan: the gate refuses, somebody captures again and sends the same file again."""
        self.assertEqual(len(RECORDED), 22)
        for line in RECORDED:
            plan, cell, moves, *tries = line.split()
            name, of, s = plan.partition('.')[0], len(tries), Session(self.tmp / plan)
            x, y = map(int, cell.split(','))
            s.plan(plan, path=' '.join((cell, f'{x - 1 if x else 1},{y}')[n % 2] for n in range(int(moves) + 1)))
            for one in tries:
                ref, exit_code, *samples = one.split(':')
                if samples:
                    s.drag(ref, plan, int(exit_code), {'0': 'Changed board remained stable; screen check passed.', '3': 'Touch-down attempted; drag outcome uncertain.'}[exit_code], int(samples[0]), route=(cell, moves))
                else:
                    s.refused(ref, plan, route=(cell, moves))
            with self.subTest(name):
                code, checks, out = s.look(name)
                self.assertTrue(out.startswith(f'MOVE {name}, run {of} of {of} | drag.py {plan} | 2026-12-28T10:00:{3 * of - 3:02d}\n'), out)
                self.assertEqual([checks[f'run {n} of {of}'][0] for n in range(1, of)], ['-'] * (of - 1))
                self.assertEqual((code, checks['exit'][0]), {'0': (0, 'ok'), '3': (1, 'DIFFERS')}[exit_code])
                self.assertNotIn('no move was sent', out.lower())
                self.assertEqual(run('move', s.folder, f'{name}#{of}'), (code, out, ''))   # the number of the newest run is the same question
                self.no_answer(('move', s.folder, f'{name}#1'), f'the newest run of `{name}` is run {of}. `move` answers for the newest run only, not for run 1')

    def test_an_older_run_that_touched_the_board_is_never_hidden(self):
        """The other order: the move was sent, and the newest run sent nothing. `No move was sent` would be a wrong answer, for a move of spin.sh and for one of drag.py."""
        for n, (first, code) in enumerate((first, code) for first in ('spin.sh', 'drag.py') for code in (0, 3, None)):
            for newest in ('refused', 'stopped', 'dry'):
                name, s = f'd{n}{newest}', Session(self.tmp / f'd{n}{newest}')
                if first == 'spin.sh':
                    s.spin(name, code, message='The reason.')
                else:
                    s.plan(f'{name}.log')
                    s.drag('ref.raw', f'{name}.log', code, 'The reason.')
                if newest == 'refused':
                    s.refused('ref2.raw', f'{name}.log')
                else:
                    s.stop(name, *(('--combo-policy=auto', 1) if newest == 'stopped' else ('--first-combos=5+ --dry', 0)))
                with self.subTest(first=first, code=code, newest=newest):
                    got, checks, out = s.look(name)
                    self.assertTrue(out.startswith(f'MOVE {name}, run 2 of 2 | {"drag.py" if newest == "refused" else "spin.sh"} {name}.log | '), out)
                    self.assertEqual((got, list(checks)), (1, ['run 1 of 2', 'exit']))
                    self.assertEqual((checks['run 1 of 2'][0], checks['exit'][0]), ('?' if code is None else 'SENT', '-'))
                    self.assertTrue(checks['run 1 of 2'][1].startswith(f'{first} {name}.log | 2026-12-28T10:00:00 | exit={"?" if code is None else code}, the board changed: yes ('), checks)
                    self.assertIn('This run sent nothing, but run 1 of 2 ' + ('can have been sent' if code is None else 'WAS SENT'), checks['exit'][1])
                    self.assertNotIn('no move was sent', out.lower())
                    self.assertEqual(out.splitlines()[-1], f'NOT A PASS: run 1 of 2 {checks["run 1 of 2"][0]}. Look at the screen')

    def test_two_runs_that_touched_the_board(self):
        """The checks are those of the newest one. The exit code is 1, because the older one is not checked here."""
        s = self.session
        s.spin('d3', status='changed=yes combos_seen=5 combos_planned=7')
        s.spin('d3', status='changed=yes combos_seen=7 combos_planned=7', picture=GALLERY)
        code, checks, _ = s.look('d3')
        self.assertEqual((code, [checks[part][0] for part in ('run 1 of 2', 'exit', 'combos')]), (1, ['SENT', 'ok', 'ok']))
        self.assertTrue(checks['as planned'][1].startswith('27 of the 27 runes'), checks)

    def test_only_runs_that_sent_nothing(self):
        s = self.session
        s.stop('p2', '--dry', 0)
        for n in range(2):
            s.refused(f'ref{n}.raw', 'p2.plan')
        code, checks, out = s.look('p2')
        self.assertEqual((code, [word for word, _ in checks.values()]), (0, ['-', '-', '-']))
        self.assertIn('exit=1, it stopped before the touch. No move was sent, in none of the 3 runs of this name. Refused before touch.', checks['exit'][1])
        self.assertNotIn('NOT A PASS', out)

    def test_a_dry_run_and_then_the_same_plan_by_hand(self):
        """Review 139, L8: the most usual typed send (53 recorded moves). The dry run is not the answer for the move that went out after it."""
        s = self.session
        s.stop('n2', '--first-combos=5+ --dry', 0)
        s.plan('n2.log')
        s.drag('n2.ref.raw', 'n2.log')
        code, checks, out = s.look()
        self.assertTrue(out.startswith('MOVE n2, run 2 of 2 | drag.py n2.log | 2026-12-28T10:00:02\n'), out)
        self.assertEqual(checks['run 1 of 2'], ('-', 'spin.sh n2.log | 2026-12-28T10:00:00 | exit=0, a dry run'))
        self.assertEqual((code, checks['exit']), (0, ('ok', 'exit=0, the board changed: yes (drag.py on 15 pictures: yes)')))
        self.assertNotIn('no move was sent', out.lower())

    def test_a_move_that_went_out_by_hand_after_the_refusal_of_spin_sh(self):
        s = self.session
        s.spin(code=1, samples=0, changed=False)
        s.drag('n2.ref.raw', 'n2.log')
        code, checks, out = s.look()
        self.assertIn('MOVE n2, run 2 of 2 | drag.py n2.log | ', out)
        self.assertEqual((code, checks['exit']), (0, ('ok', 'exit=0, the board changed: yes (drag.py on 15 pictures: yes)')))
        s.refused('n2.ref.raw', 'n2.log')   # one more try: replay_session keeps only the last typed drag of a name of spin.sh
        code, checks, _ = s.look()
        self.assertEqual((code, [word for word, _ in checks.values()]), (1, ['-', 'SENT', '-']))
        self.assertIn('This run sent nothing, but run 2 of 3 WAS SENT', checks['exit'][1])

    def test_a_drag_that_no_spin_sh_made_is_a_run_of_its_own(self):
        """A drag belongs to a spin.sh only while that one runs, is no dry run, and has this picture and this plan. Else a person sent the plan, and the answer must say so."""
        for name, end, options, ref, word, words in (('e1', 1, '--combo-policy=auto', 'e1.ref.raw', '-', 'exit=1, it stopped before the touch'),      # it stopped before its drag
                                                     ('e2', None, '--combo-policy=auto', 'new.raw', '?', 'exit=?, and drag.py wrote no line'),            # somebody ended it: the drag has another picture
                                                     ('e3', None, '--dry', 'e3.ref.raw', '-', 'exit=?, a dry run')):                                      # a dry run that has no exit line
            s = self.session
            s.say(name, f'guarded spin {options} | {name}.log')
            if end is not None:
                s.say(name, f'guarded spin exit {end} | do not retry automatically')
            s.plan(f'{name}.log')
            s.drag(ref, f'{name}.log')
            with self.subTest(name):
                code, checks, out = s.look(name)
                self.assertTrue(out.startswith(f'MOVE {name}, run 2 of 2 | drag.py {name}.log | '), out)
                self.assertEqual((checks['run 1 of 2'][0], checks['run 1 of 2'][1].split(' | ')[-1]), (word, words))
                self.assertEqual((code, checks['exit'][0]), (int(word == '?'), 'ok'))

    def test_a_name_in_capital_letters_is_the_same_name(self):
        """`q1.log` and `Q1.log` are one file on Windows, and drag.py writes the name as somebody typed it."""
        s = self.session
        for plan in ('q1.log', 'Q1.log'):
            s.plan(plan)
        s.refused('ref.raw', 'q1.log')
        s.drag('ref2.raw', 'Q1.log')
        for name in ('q1', 'Q1', 'q1#2'):
            code, checks, out = s.look(name)
            self.assertTrue(out.startswith('MOVE Q1, run 2 of 2 | drag.py Q1.log | '), out)
            self.assertEqual((code, checks['run 1 of 2'][0], checks['exit'][0]), (0, '-', 'ok'))

    def test_the_status_line_belongs_to_the_move_of_spin_sh(self):
        """The same plan went out two times: by spin.sh, and then by hand. STATUS came before the second one and says nothing about it."""
        s = self.session
        s.spin(status='changed=yes combos_seen=7 combos_planned=7')
        self.assertEqual(s.look()[1]['combos'], ('ok', 'combos_seen=7 combos_planned=7'))
        s.drag('n2.ref.raw', 'n2.log', 3, 'Touch-down attempted; drag outcome uncertain.', changed=False)
        _, checks, out = s.look()
        self.assertIn('MOVE n2, run 2 of 2 | drag.py n2.log | ', out)
        self.assertEqual((checks['exit'][0], checks['combos'][0]), ('?', '?'))
        self.assertIn('the board changed: no (drag.py on 15 pictures: no)', checks['exit'][1])

    def test_a_run_that_was_ended_in_the_middle_of_a_drag(self):
        """drag.py began and has no exit line. The exit code 1 of spin.sh is no proof that nothing was sent: Windows gives it to a program that somebody ended."""
        self.session.spin(code=None, spin_code=1)
        code, checks, out = self.session.look()
        self.assertEqual((code, checks['exit'][0]), (1, '?'))
        self.assertIn('There is no exit line', checks['exit'][1])
        self.assertNotIn('no move was sent', out.lower())

    def test_a_log_that_could_hide_a_newer_run(self):
        s = self.session
        s.spin()
        s.write()
        log = s.folder / 'actions.log'
        good = log.read_bytes()
        log.write_bytes(good + b'2026-12-28T10:01:00+08:00 | drag-gate-99.raw | n2.ref.raw | n2.lo')
        self.no_answer(('move', s.folder, 'n2'), 'actions.log: the last line is cut (it has no line feed). It can be a newer run of this move')
        log.write_bytes(good + b'2026-12-28T10:01:00+08:00 | drag-gate-99.raw | another form of the first line\n')
        self.no_answer(('move', s.folder, 'n2'), f'actions.log line {len(s.lines) + 1}: the first line of drag-gate-99.raw cannot be read. It can be a newer run of this move')

    # ---- the plan file
    def test_a_plan_file_with_another_ending(self):
        """Review 139, L5: `it has no move r30`, and the log had it. 154 of 1,055 recorded drags had a .txt plan. The second one is a route that a person wrote."""
        s = self.session
        s.plan('r30.txt')
        (s.folder / 'r31.txt').write_text(f'# hand route\npath={PATH}\n', encoding='utf-8')
        for name, combos in (('r30', '7'), ('r31', '?')):
            with self.subTest(name):
                s.drag(f'{name}.ref.raw', f'{name}.txt')
                code, checks, out = s.look(name)
                self.assertTrue(out.startswith(f'MOVE {name}, run 1 of 1 | drag.py {name}.txt | '), out)
                self.assertEqual((code, checks['exit'][0], checks['combos'][1]), (0, 'ok', f'combos_seen=? combos_planned={combos}: not read'))

    def test_a_plan_that_somebody_made_again(self):
        """gods-night/b, w4h: three plans with one name. The board and the combos of another plan say nothing about the move that was sent."""
        s = self.session
        for name, path, words in (('a1', PATH.replace('2,1', '3,1', 1), 'a path from 3,1 with 11 moves'), ('a2', PATH + ' 5,4', 'a path from 2,1 with 12 moves'), ('a3', '', 'not one path'), ('a4', f'{PATH}\npath={PATH}', 'not one path')):
            with self.subTest(name):
                s.spin(name)
                self.assertEqual(s.look(name)[0], 0)
                s.plan(f'{name}.log', path=path)
                self.no_answer(('move', s.folder, name), f'{name}.log: this is not the plan that was sent. actions.log says from 2,1 with 11 moves, and the file has {words}. ')
                s.refused('ref2.raw', f'{name}.log')   # a run that sent nothing needs no plan
                self.assertEqual(s.look(name)[1]['exit'][0], '-')

    def test_when_nobody_can_count_the_runes(self):
        s = self.session
        for n, (change, words) in enumerate((
                (lambda name, last: last.unlink(), 'post.raw is not there'), (lambda name, last: last.write_bytes(b'cut'), 'is no raw capture (a file of 3 bytes)'),
                (lambda name, last: s.plan(f'{name}.log', rows=RELEASE[:4]), 'the log of the move has no BOARD_AFTER_ROW'),
                (lambda name, last: s.plan(f'{name}.log', rows=(RELEASE[0].replace('Heart', 'Heart+'), *RELEASE[1:])), 'the board has marked runes'),
                (lambda name, last: s.plan(f'{name}.log', more='NO_SOLVABLE=Water'), 'the board has marked runes'))):
            with self.subTest(words):
                change(f'u{n}', s.spin(f'u{n}', picture=GALLERY))
                code, checks, _ = s.look(f'u{n}')
                self.assertEqual((code, checks['as planned'][0]), (0, '?'))
                self.assertIn(words, checks['as planned'][1])

    def test_another_board_after_the_move(self):
        self.session.spin(picture=np.roll(GALLERY, 90, axis=1))
        there, left = map(int, re.match(r'(\d+) of the (\d+) runes', self.session.look()[1]['as planned'][1]).groups())
        self.assertEqual(left, 27)
        self.assertLess(there, 14)

    def test_the_runes_that_a_plan_leaves(self):
        """Two waves: zzz goes, the runes above it fall, and then qqq stands in a line."""
        grid = session_look.left_by([list(row) for row in ('abcdef', 'bcdefa', 'cdqfab', 'zzzqqc', 'defabd')])
        self.assertEqual([''.join(rune or '.' for rune in row) for row in grid], ['.....f', 'ab.dea', 'bccefb', 'cddfac', 'defabd'])
        self.assertEqual([''.join(rune or '.' for rune in row) for row in session_look.left_by([row.split(',') for row in RELEASE])][3], 'WaterWoodHeartLightDarkDark')

    def test_folders_and_names_without_an_answer(self):
        s = self.session
        self.no_answer(('move', self.tmp / 'no', 'n2'), 'there is no such folder')
        self.no_answer(('move', s.folder, 'n2'), 'actions.log: there is no such file')
        s.spin()
        s.look()
        self.no_answer(('move', s.folder, 'n3'), 'it has no move `n3`. The last moves in it: n2')
        (s.folder / 'n2.log').unlink()
        self.no_answer(('move', s.folder, 'n2'), 'n2.log: the log of the move is not there')
        (s.folder / 'turns.jsonl').write_text('{}\n', encoding='utf-8')
        self.no_answer(('move', s.folder, 'n2'), 'a folder of turn.py')
        service = app.Service(self.tmp / 'session')
        service.start()
        service.write()
        self.no_answer(('move', service.folder, 't001'), 'a session of the app. Use `python bridge/session_report.py`')


class Note(Folder):
    """Rule 9 of the session plan: one line after each step."""
    NOW = datetime(2026, 12, 28, 10, 21, 40, 999)

    def setUp(self):
        super().setUp()
        (self.tmp / '2.4').mkdir()
        self.log = self.file('2.4/g1.log', b'x')
        os.utime(self.log, (datetime(2026, 12, 28, 10, 12, 5).timestamp(),) * 2)
        self.page = self.tmp / 'SESSION.md'

    def note(self, step='2.4', result='proven', files=('2.4/g1.log',), start=None, now=NOW):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = session_look.note(SimpleNamespace(run=self.tmp, step=step, result=result, files=list(files), start=start), now)
        line = self.page.read_text(encoding='utf-8').split('\n')[-2]
        self.assertEqual((code, out.getvalue()), (0, f'{self.page}: {line}\n'))
        return line

    def test_the_line(self):
        self.assertEqual(self.note(), '- 2.4 | start 2026-12-28 10:12:05 (time of the first file) | end 2026-12-28 10:21:40 | proven | 2.4/g1.log')
        self.assertEqual(self.note('2.5', 'not-proven', (), now=datetime(2026, 12, 28, 10, 40)), '- 2.5 | start 2026-12-28 10:21:40 (end of 2.4) | end 2026-12-28 10:40:00 | not proven | -')
        self.assertEqual(self.note('2.22-wood', 'stop', ('2.4', str(self.log)), '10:41', datetime(2026, 12, 28, 10, 45)), '- 2.22-wood | start 2026-12-28 10:41:00 | end 2026-12-28 10:45:00 | stop | 2.4, 2.4/g1.log')

    def test_the_start(self):
        self.note('3.4', now=datetime(2026, 12, 27, 18, 0), start='17:00')
        self.assertIn(' | start 2026-12-28 10:12:05 (time of the first file) | ', self.note())   # the end of another day is not the start of this step
        self.assertIn(' | start 2026-12-27 23:30:00 | ', self.note(start='2026-12-27 23:30'))
        self.page.unlink()
        self.assertIn(' | start ? | ', self.note(result='stop', files=()))
        self.page.unlink()
        os.utime(self.log, (datetime(2026, 12, 28, 10, 21, 41).timestamp(),) * 2)
        self.assertIn(' | start ? | ', self.note())   # a file that is younger than the end of the step says nothing about its start

    def test_what_was_there_stays(self):
        old = '# Session\r\ncommit 494f686\r\n- a line of the commander | end | proven |'.encode()
        self.page.write_bytes(old)
        self.note()
        self.assertTrue(self.page.read_bytes().startswith(old + b'\n- 2.4 | start '))
        first = self.page.read_bytes()
        self.note('2.5')
        self.assertTrue(self.page.read_bytes().startswith(first + b'- 2.5 | start 2026-12-28 10:21:40 (end of 2.4) | '))

    def test_a_file_outside_the_run_folder_keeps_its_name(self):
        with tempfile.TemporaryDirectory() as other:
            path = Path(other) / 'g01.mp4'
            path.write_bytes(b'x')
            self.assertTrue(self.note(files=(str(path),)).endswith(f' | proven | {path.as_posix()}'))

    def test_nothing_is_written_without_a_right_line(self):
        self.page.write_bytes(b'old\n')
        for args, words in ((('2.4', 'proven'), 'needs the files that show it'), (('2.4', 'proven', '2.4/no.log'), 'there is no such file'), (('2 4', 'stop'), 'a step is 1 to 40 letters'), (('2.4|x', 'stop'), 'a step is'),
                            (('2.4\n- 2.5', 'stop'), 'a step is'), (('2.4', 'stop', 'a|b'), 'cannot stand in the line'), (('2.4', 'stop', '--start', '25:00'), 'give HH:MM'), (('2.4', 'stop', '--start', '2099-01-01 10:00'), 'after the end'),
                            (('2.4', 'stop', '--start', '2026-12-28T10:00+08:00'), 'give HH:MM')):
            with self.subTest(args):
                self.no_answer(('note', self.tmp, *args), words)
        self.assertEqual(run('note', self.tmp, '2.4', 'passed')[0], 2)   # only the three words of the rule
        self.no_answer(('note', self.tmp / 'no', '2.4', 'stop'), 'there is no such folder')
        self.assertEqual(self.page.read_bytes(), b'old\n')
        self.page.write_bytes('old\n'.encode('utf-16'))
        self.no_answer(('note', self.tmp, '2.4', 'stop'), 'UTF-16')

    def test_proven_needs_something_that_shows_it(self):
        """Review 139, L1: an empty shell variable in quotes and an empty step folder were taken as evidence. The plan makes every step folder before the session."""
        (self.tmp / '2.5').mkdir()
        for name, words in (('', 'an empty name shows nothing'), (' ', 'an empty name shows nothing'), ('2.5', '2.5: this folder has no file'), (self.tmp, 'this folder holds the whole run'), (self.tmp.parent, 'this folder holds the whole run'),
                            ('../' + self.tmp.name, 'this folder holds the whole run')):
            with self.subTest(name):
                self.no_answer(('note', self.tmp, '2.5', 'proven', '2.4/g1.log', name), words, 'Nothing was written')
        self.no_answer(('note', self.tmp, '2.5', 'stop', ''), 'an empty name shows nothing')   # an empty name is a mistake with each result
        self.assertFalse(self.page.exists())
        self.assertTrue(self.note('2.5', 'stop', ('2.5',)).endswith(' | stop | 2.5'))   # a stop claims nothing
        self.assertTrue(self.note('2.4', files=('2.4',)).endswith(' | proven | 2.4'))      # a folder with a file
        (self.tmp / '2.5/deep').mkdir()
        (self.tmp / '2.5/deep/x.log').write_bytes(b'')   # `same-shots` prints nothing when all is right: an empty file can be the evidence
        self.assertTrue(self.note('2.5', files=('2.5',)).endswith(' | proven | 2.5'))

    def test_the_command_takes_the_time_of_the_pc(self):
        os.utime(self.log, (datetime(2020, 1, 2, 3, 4, 5).timestamp(),) * 2)
        code, out, err = run('note', self.tmp, '2.4', 'proven', self.log)
        self.assertEqual((code, err), (0, ''))
        self.assertRegex(out, r': - 2\.4 \| start 2020-01-02 03:04:05 \(time of the first file\) \| end \d{4}-\d\d-\d\d \d\d:\d\d:\d\d \| proven \| 2\.4/g1\.log\n$')


class OnlyFiles(Folder):
    def test_no_command_starts_a_program_opens_a_connection_or_writes(self):
        """`note` writes one file. Nothing else changes a file, and none of them could reach a phone."""
        session, service = Session(self.tmp / 'run'), app.Service(self.tmp / 'session')
        session.spin(picture=GALLERY)
        session.look()
        service.start()
        for n in (1, 2):
            service.plan(f't00{n}', f'plan {n}', shot(n))
        service.write()
        one, other = self.file('a.raw', raw(frame(GOEND, 'two_a81'))), self.file('b.raw', raw(frame(GOEND, 'one_b5')))
        files = lambda: {p: p.read_bytes() for p in self.tmp.rglob('*') if p.is_file()}   # noqa: E731
        before = files()
        refuse = mock.Mock(side_effect=AssertionError('a program or a connection'))
        with mock.patch.object(subprocess, 'Popen', refuse), mock.patch.object(subprocess, 'run', refuse), mock.patch.object(os, 'system', refuse), mock.patch.object(socket, 'socket', refuse):
            for args in (('rows', one, other), ('hp', one), ('marks', one), ('same-shots', service.folder), ('move', session.folder, 'n2')):
                with self.subTest(args[0]):
                    self.assertEqual(run(*args)[::2], (0, ''))
            self.assertEqual(files(), before)
            self.assertEqual(run('note', session.folder, '2.3', 'stop')[::2], (0, ''))
        self.assertEqual({p for p, data in files().items() if before.get(p) != data}, {session.folder / 'SESSION.md'})
        refuse.assert_not_called()

    def test_a_fault_is_no_answer(self):
        """The exit code 1 of an exception of Python would say that something differs."""
        with mock.patch.object(session_look, 'read', side_effect=RuntimeError('x')):
            self.assertEqual(run('hp', self.tmp / 'a.png'), (2, '', 'session_look hp: fault: RuntimeError: x\n'))


class Words(unittest.TestCase):
    def test_the_tools_still_write_the_lines_that_move_reads(self):
        """A line of another form would hide a run, and `move` would answer for an older one."""
        for tool, lines in (('spin.sh', ('record "$d" "$name | guarded spin ${options[*]} | $name.log"', 'record "$d" "$name | guarded spin exit $rc | do not retry automatically"', 'record "$d" "$name | $status"')),
                            ('drag.py', ('gate = run / f"drag-gate-{time.time_ns()}.raw"', '{gate.name} | {ref.name} | {plan.name} | animated={listed} | guard one drag from {path[0]}, {len(path)-1} moves',
                                         "record(log, f'{gate.name} | exit={code} | {message}')", 'samples={attempt.samples} ', "f'changed={attempt.saw_change} ")),
                            ('taps.py', (' launched={result[\'launched\']}/{result[\'planned\']} still_charged={result[\'still_charged\']}',))):
            source = (HERE / tool).read_text(encoding='utf-8')
            for line in lines:
                with self.subTest(tool):
                    self.assertIn(line, source)


class Help(unittest.TestCase):
    def test_the_help_names_each_command_and_the_exit_codes(self):
        code, out, err = run('--help')
        self.assertEqual((code, err), (0, ''))
        self.assertIn('session_look', helptext.topics())
        text = helptext.text('session_look')
        self.assertIn(text.split('\n')[0], out)
        for command in ('rows A.raw B.raw', 'hp FRAME', 'marks FRAME', 'same-shots SESSION-FOLDER', 'move RUN NAME', 'note RUN STEP proven|not-proven|stop'):
            self.assertIn(command, text)
            self.assertIn(command, session_look.__doc__)
        for word in ('EXIT CODES', 'DIFFERS', 'STOP', 'SENT', 'NOT A PASS', 'run 2 of 2', 'NOT proven in a phone session'):
            self.assertIn(word, text)
        self.assertEqual(run()[0], 2)


if __name__ == '__main__':
    unittest.main()
