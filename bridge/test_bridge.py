"""Work order 120: the bridge through its HTTP interface. No recordings, no device, no adb: the frames are the fixtures of the tools (a gallery board, HP bars, two GO/END boards) on a grey
picture. The planner, the gate (drag.execute_plan) and the wave rules are the real ones; only the text reading of the screen (turn.scan, OCR) is a stand-in, because no fixture has a HUD."""
import contextlib
import copy
import http.client
import io
import itertools
import json
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402
import bar_ends  # noqa: E402
import clock as clocks  # noqa: E402
import core  # noqa: E402
import cv2  # noqa: E402
import defender  # noqa: E402
import drag  # noqa: E402
import enemy  # noqa: E402
import nodepool  # noqa: E402
import numpy as np  # noqa: E402
import options  # noqa: E402
import phone_texts  # noqa: E402
import replay_client  # noqa: E402
import replay_session  # noqa: E402
import rules  # noqa: E402
import server  # noqa: E402
import status  # noqa: E402
import touch_profile  # noqa: E402
import turn  # noqa: E402
import wave_change  # noqa: E402
import wave_look  # noqa: E402

FIX = seam.SCRIPTS / 'fixtures'
PLAIN = cv2.imread(str(FIX / 'turn-plain.png'))
SCREEN = dict(warnings=[], result=False, dialog=[], buttons=[], transition=False, hp=(900, 1000), enemy_cd=None, cd_complete=False)
FEW = ('--search-ms=0', '--search-states=20000')
OPENED, WATCH = [], [False]
sys.addaudithook(lambda event, args: OPENED.append(str(args[0])) if WATCH[0] and event in ('open', 'os.listdir', 'os.scandir') and args else None)


def other_board(shift=1):
    """The gallery board with its rows moved: every cell shows a rune, most of them another one."""
    return np.roll(PLAIN, 90 * shift, axis=0)


COUNT = itertools.count(1)
MODES = ('preview', 'auto-wave')
again = replay_client.another   # the same screen in a second capture


def raw(image, board=None):
    """Raw bytes of IMAGE as a new capture: a running number in the first pixel, because two captures of a phone are other bytes when anything moves (nothing moves: test_still_screen.py)."""
    image = image.copy()
    if board is not None:
        image[620:1070] = board
    image[0, 0] = tuple(next(COUNT).to_bytes(3, 'little'))
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()


STROKES = dict(a=(0, 3, 0, 9), b=(0, 9, 6, 9), c=(7, 16, 6, 9), d=(13, 16, 0, 9), e=(7, 16, 0, 3), f=(0, 9, 0, 3), g=(6, 9, 0, 9), h=(0, 3, 3, 9))   # rows and columns of the strokes of a digit
DIGITS = ('abcdef', 'hbc', 'abged', 'abgcd', 'fgbc', 'afgcd', 'afgedc', 'abc', 'abcdefg', 'abcdfg')


def counts(out, chests, coins):
    """The two counts of a stage drawn on the frame OUT: digits of straight strokes at the place, in the size and in the two colours of the real ones (no picture of a real number is in the repository)."""
    for left, value, colour in ((41, chests, (235, 235, 235)), (101, coins, (40, 215, 250))):
        for n, digit in enumerate(str(value)):
            x = left + 13 * n
            out[107:127, x - 2:x + 11] = 20
            for stroke in DIGITS[int(digit)]:
                top, bottom, first, last = STROKES[stroke]
                out[109 + top:109 + bottom, x + first:x + last] = colour
    return out


def scene(out, shade):
    """Another scene behind the two counts: the part of it that the wave signal of the tools compares, right of the numbers."""
    out[100:135, 150:190] = shade
    return out


def frame(board=PLAIN, bars='one_b5', art=45, arena=False, count=None, sky=45):
    """Raw bytes of a frame: BOARD, the HP bars of the fixture BARS (None: no bar), ART = the enemy picture, ARENA = the mark of the arena, COUNT = the chest and the coin count, SKY = the scene behind them."""
    out = np.full((1170, 540, 3), 45, np.uint8)
    out[150:420] = art
    if count:
        counts(scene(out, sky), *count)
    if bars:
        out[424:458, 88:456] = cv2.imread(str(FIX / 'wo117' / f'bars-{bars}.png'))
    if arena:
        out[wave_change.ARENA_AT] = cv2.imread(str(wave_change.ARENA_MARK))
    return raw(out, board)


def filled(percent, arena=False, **look):
    """A frame with one HP bar at PERCENT (the full bar of the fixture with its right part empty)."""
    out = drag.raw_frame(frame(bars='one_a100', arena=arena, **look)).copy()
    (x0, x1, _), = enemy.hp_bars(out)
    out[447:451, x0 + round((x1 - x0) * percent / 100):x1 + 4 * (percent < 100)] = (12, 13, 12)   # the fill of a full bar, and the empty track, go on for 4 columns behind X1 (bar_ends.BEHIND)
    return out


def veil(frame, first=180, last=380, strength=0.35, colour=(255, 255, 255), rows=slice(420, 460)):
    """FRAME with a translucent ring in front of the columns FIRST to LAST of the bars, as a shield effect draws it."""
    out = frame.copy()
    part = out[rows, first:last].astype(float)
    out[rows, first:last] = (part * (1 - strength) + np.array(colour) * strength).round().astype(np.uint8)
    return out


def three_bars(**look):
    """A frame with a crop of a recorded enemy that has three full HP bars (gods-night/b m43). The tools read the two lower ones."""
    out = drag.raw_frame(frame(bars=None, **look)).copy()
    out[408:458, 88:456] = cv2.imread(str(HERE / 'golden' / 'three-bars.png'))
    return out


def heart(covered=True, board=PLAIN, **look):
    """Raw bytes of one of two captures of ONE untouched screen (2026-12-25, 23:31; golden/bar-behind-heart.png has the rows of the bar only): a heart of the last move in front of the left end of the enemy HP bar,
    or (COVERED false) the same bar without it."""
    out = drag.raw_frame(frame(bars=None, **look)).copy()
    out[424:458, 88:456] = cv2.imread(str(HERE / 'golden' / 'bar-behind-heart.png'))[0 if covered else 34:][:34]
    return raw(out, board)


def shape(cells):
    """Raw bytes of a frame with the gold border of a shape round CELLS, drawn over the plain board (issue #132). The solver asks eight points of each edge, none near a corner: gold corners are the mark of a position."""
    out = filled(80)
    for x, y in cells:
        left, top = 90 * x, 620 + 90 * y
        across, down = (left + 15, left + 75), (top + 15, top + 75)
        for beside, rows, columns in (((x, y - 1), (top - 4, top + 7), across), ((x, y + 1), (top + 86, top + 97), across), ((x - 1, y), down, (max(0, left - 4), left + 5)), ((x + 1, y), down, (left + 86, left + 95))):
            if beside not in cells:
                out[slice(*rows), slice(*columns)] = (45, 115, 140)
    return raw(out)


def with_icon(picture, name, side=None):
    """PICTURE (540x1170) with the skill icon NAME of the tracked examples of defender.py under a `CD` label, and with the timed mark SIDE at the left edge: the service names it as on a recorded
    frame (the way of the recorder of the app, android/app/src/test/record/record_answers.py)."""
    folder, x = FIX / 'defender', 88
    label = cv2.imread(str(folder / 'cd.png'), cv2.IMREAD_GRAYSCALE)   # how red each pixel of the label is
    spot = picture[226:226 + label.shape[0], x:x + label.shape[1]]
    spot[:] = 45
    spot[..., 2] = np.minimum(45 + label.astype(int), 255)
    for top, left, file in [(defender.SLOT_TOP - defender.MARGIN, x + defender.SLOT_LEFT - defender.MARGIN, name)] + ([(313, 2, side)] if side else []):
        icon = cv2.imread(str(folder / f'{file}.png'))
        picture[top:top + icon.shape[0], left:left + icon.shape[1]] = icon
    return picture


class Http(unittest.TestCase):
    """A service and an app that share a clock which only the test moves (work order 130, issue #84): how long the machine really takes changes no verdict. The real clock jumps by one hour at
    each look here, so a rule of the service or of the tools that asks it fails these tests at once, and not only on a busy machine."""
    @classmethod
    def setUpClass(cls):
        hours = itertools.count(10_000, 3600)
        cls.jumps = patch.object(time, 'monotonic', lambda: float(next(hours)))
        cls.jumps.start()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.clock = clocks.Hand()
        cls.service = replay_client.Service(Path(cls.tmp.name), warm=False, speeds=dict(full=(FEW, None)), clock=cls.clock)
        cls.service.bridge.seam.pool = nodepool.Pool()   # the node processes of the service, without the OCR engine
        cls.service.bridge.reader = object()
        cls.scan = patch.object(turn, 'scan', lambda *_: dict(SCREEN, **cls.screen))
        cls.scan.start()
        cls.screen = {}

    @classmethod
    def tearDownClass(cls):
        cls.scan.stop()
        cls.service.__exit__()
        cls.tmp.cleanup()
        cls.jumps.stop()

    def setUp(self):
        type(self).screen = {}
        self.app = self.service.app()
        self.addCleanup(self.app.http.close)
        # Work order 161: a fault inside the code of the board pane stops no plan (core._look, core._with_reading). It is a line of the log, and the answer has no `reading`: the app then has no key Board.
        # So every test of a service fails on such a line, whatever it is about. A test that makes the fault itself empties this list.
        self.pane_faults, log = [], type(self.bridge)._log.__get__(self.bridge)
        self.bridge._log = lambda s, text: (self.pane_faults.append(text) if 'no reading for the board pane' in text else None, log(s, text))[1]
        self.addCleanup(lambda: self.assertEqual(self.pane_faults, []))
        self.addCleanup(vars(self.bridge).pop, '_log')

    @property
    def bridge(self):
        return self.service.bridge

    @property
    def session(self):
        return self.bridge.session

    def capture(self, picture=None):
        """ONE capture of PICTURE, made now: it keeps its time stamp. (Bytes without a stamp are a new capture each time they go out: replay_client.App.)"""
        return replay_client.taken(picture or frame(), self.clock.stamp())

    def auto(self, first=None):
        """An auto-wave session (the icon of the fixture picture is said to be read: the label that a plan gives as `enemy_icon`)."""
        label = defender.read(drag.raw_frame(first or raw(filled(80)))).label
        self.app.start(mode='auto-wave')
        self.app.post('session/wave', dict(step='same', icon_read=label))

    def go(self, planning, live):
        plan = self.app.plan(planning)
        self.assertIn('plan', plan, plan)
        answer = self.app.confirm(plan['plan'], lambda: live)
        self.assertTrue(answer.get('go'), answer)
        return plan['plan']

    def after(self, plan, picture):
        """The two settled frames after a move, 1.5 s apart."""
        first = self.app.result(plan, picture)
        self.assertFalse(first['settled'], first)
        self.clock.forward(1.5)
        return self.app.result(plan, again(picture))

    def judged(self, plan, picture):
        """The last word about the screen PICTURE: a new capture of it as long as the service asks for one."""
        answer, n = self.after(plan, picture), 2
        while 'again_ms' in answer:
            self.assertLess(n, 10, answer)
            self.clock.forward(answer['again_ms'] / 1000)
            answer, n = self.app.result(plan, again(picture, n)), n + 1
        return answer


class Transport(Http):
    def ask(self, method='POST', path='/v1/session/start', body=b'{"mode":"preview"}\n', headers=None):
        self.app.http.request(method, path, body, headers or {})
        reply = self.app.http.getresponse()
        return reply.status, json.loads(reply.read())

    def test_no_token_or_a_wrong_token_is_refused_for_every_call(self):
        for headers in ({}, {'X-Bridge-Token': ''}, {'X-Bridge-Token': 'x' * 40}, {'X-Bridge-Token': self.service.token[:-1]}):
            for method, path in [('GET', '/v1/health')] + [('POST', '/v1/' + n) for n in server.FIELDS]:
                self.assertEqual(self.ask(method, path, None if method == 'GET' else b'{}\n', headers)[0], 401, (headers, path))
        self.assertEqual(self.ask('GET', '/v1/health', None, {'X-Bridge-Token': self.service.token})[0], 200)

    def test_one_connection_serves_many_requests(self):
        self.app.start()
        sock = self.app.http.sock
        for _ in range(3):
            self.app.start()
        self.assertIs(self.app.http.sock, sock)

    def test_an_oversized_body_is_refused_before_it_is_read(self):
        status, _ = self.ask(path='/v1/plan', body=b'', headers={'X-Bridge-Token': self.service.token, 'Content-Length': str(server.MAX_BODY + 1)})
        self.assertEqual(status, 413)

    def test_requests_that_are_not_valid(self):
        token = {'X-Bridge-Token': self.service.token}
        for body in (b'', b'{', b'[]\n', b'{"mode":"fast"}\n', b'{"mode":"preview","flags":{"--dry":""}}\n', b'{"mode":"preview","frames":[4]}\nab', b'{"mode":"preview","flags":["--start=0,0"]}\n',
                     b'{"mode":"auto-wave","flags":{"--stop-cell":"1,1"}}\n', b'{"mode":"preview","team":"../x"}\n', b'{"mode":"preview","hp_floor":5}\n'):
            self.assertEqual(self.ask(body=body, headers=token)[0], 400, body)
        self.assertEqual(self.ask(path='/v1/plan', body=b'{"session":"0"}\n', headers=token)[0], 400)
        self.assertEqual(self.ask(path='/v1/other', headers=token)[0], 404)

    def test_a_path_in_a_request_is_never_opened(self):
        secret = Path(self.tmp.name) / 'secret-file.raw'
        secret.write_bytes(frame())
        text = str(secret)
        self.app.start(stage=text)
        WATCH[0] = True
        try:
            for name, body in (('plan', dict(device=replay_client.DEVICE, frame=text)), ('session/start', dict(mode='preview', stage=text))):
                answer = self.app.post(name, body)
                self.assertTrue('refused' in answer or 'session' in answer)
            for name, body in (('plan', dict(device=replay_client.DEVICE, path=text)), ('plan', dict(device=replay_client.DEVICE, frame=text, flags={'--shocked-series': ','.join([text] * 4)})),
                               ('session/start', dict(mode='preview', team=text)), ('session/start', dict(mode='preview', defender=text)), ('plan', dict(device=replay_client.DEVICE, frames=text))):
                with self.assertRaisesRegex(ValueError, '^400 '):
                    self.app.post(name, body)
        finally:
            WATCH[0] = False
        self.assertEqual([p for p in OPENED if 'secret-file' in p], [])

    def test_only_one_private_address(self):
        for good in ('127.0.0.1', '::1', '192.168.1.5', '10.0.0.5', str(server.SHARED[5])):
            self.assertEqual(server.address(good), good)
        for bad in ('0.0.0.0', '::', '8.8.8.8', '', 'localhost', '192.168.1.5/24'):
            with self.assertRaises(ValueError):
                server.address(bad)

    def test_the_token_is_made_once_and_short_ones_are_refused(self):
        path = Path(self.tmp.name) / 'deep' / 'token.txt'
        with patch.dict('os.environ'):
            server.os.environ.pop(server.TOKEN_ENV, None)
            token = server.read_token(path)
            self.assertGreaterEqual(len(token), 40)
            self.assertEqual(server.read_token(path), token)
            server.os.environ[server.TOKEN_ENV] = 'short'
            with self.assertRaises(ValueError):
                server.read_token(path)

    def test_the_process_cannot_start_adb(self):
        for start in (subprocess.run, subprocess.check_output, subprocess.Popen):
            with self.assertRaises(seam.NoDevice):
                start(['adb', 'devices'])
        with self.assertRaises(seam.NoDevice):
            subprocess.run(['node', str(turn.PHONE / 'autospin.js'), '--legacy-live'])


class Broken(Http):
    """Requests that http.server answered by itself in round 1."""

    def wire(self, data):
        with socket.create_connection(('127.0.0.1', self.service.server.server_port), timeout=20) as line:
            line.sendall(data)
            line.shutdown(socket.SHUT_WR)
            out = b''
            with contextlib.suppress(ConnectionError):
                while part := line.recv(65536):
                    out += part
            return out

    def test_another_method_needs_the_token_and_says_nothing(self):
        for method in ('PUT', 'DELETE', 'HEAD', 'OPTIONS', 'PATCH', 'TRACE', 'CONNECT', 'NONSENSE'):
            for token, code in ((b'', b'401'), (b'X-Bridge-Token: ' + self.service.token.encode() + b'\r\n', b'405')):
                answer = self.wire(method.encode() + b' /v1/health HTTP/1.1\r\nHost: x\r\n' + token + b'\r\n')
                self.assertEqual(answer.split()[1], code, (method, answer))
                self.assertNotIn(b'<html', answer.lower())
                self.assertNotIn(b'Python', answer)

    def test_bytes_that_are_no_request(self):
        for data in (b'\x00\xff\r\n\r\n', b'GET\r\n\r\n', b'POST /v1/plan HTTP/9.9\r\n\r\n', b'GET /' + b'x' * 70000 + b' HTTP/1.1\r\n\r\n', b'GET /v1/health HTTP/1.1\r\n' + b'a: b\r\n' * 200 + b'\r\n'):
            answer = self.wire(data)
            if len(data) < 65536 or answer:   # the end of a very long line is not read: the reset of the connection can overtake the answer
                self.assertEqual(answer.split()[1:2], [b'400'], (data[:30], answer[:200]))
            self.assertNotIn(b'<html', answer.lower())
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(self.wire(b'GET /v1/health\r\n\r\n'), b'')   # HTTP/0.9
        self.assertEqual(said.getvalue(), '')
        self.app.start()   # the service still answers

    def test_a_request_that_cannot_be_read_stops_auto_wave(self):
        for body in (dict(nonsense=1), dict(frames=[7])):
            self.auto()
            with self.assertRaisesRegex(ValueError, '^400 '):
                self.app.post('plan', body)
            self.assertEqual(self.app.plan(raw(filled(80)))['refused']['code'], 'auto_stopped')

    def test_the_text_of_an_error_has_no_path(self):
        with self.assertRaises(ValueError) as caught:
            self.app.start(team='no-such-team')
        self.assertIn('no-such-team', str(caught.exception))
        self.assertNotIn('teams', str(caught.exception))
        self.assertNotIn(str(seam.ROOT.name), str(caught.exception))


class Frames(Http):
    def refused(self, *frames, **fields):
        self.app.start()
        answer = self.app.plan(*frames, **fields)
        self.assertIn('refused', answer, answer)
        return answer['refused']

    def png(self, image):
        return cv2.imencode('.png', image)[1].tobytes()

    def test_broken_frames(self):
        good = self.png(drag.raw_frame(frame()))
        huge = b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + b'IHDR' + struct.pack('>IIBBBBB', 60000, 60000, 8, 2, 0, 0, 0)
        huge += struct.pack('>I', zlib.crc32(huge[12:29])) + b'\0' * 20
        for what, data in (('short raw', frame()[:-1]), ('text', b'hello'), ('cut PNG', good[:-30]), ('huge PNG', huge), ('one colour', bytes(drag.RAW_BYTES)), ('another size', self.png(np.zeros((100, 100, 3), np.uint8))),
                           ('a changed byte', good[:5000] + bytes([good[5000] ^ 255]) + good[5001:]), ('screencap with a wrong head', bytes(seam.MAX_FRAME))):
            with self.subTest(what):
                self.assertEqual(self.refused(data)['code'], 'bad_frame')

    def test_the_formats_give_the_same_pixels(self):
        one = frame()
        small = drag.raw_frame(one)
        native = cv2.resize(small, (1080, 2340), interpolation=cv2.INTER_NEAREST)
        shot = seam.SCREENCAP + cv2.cvtColor(native, cv2.COLOR_BGR2RGBA).tobytes()
        for kind, data in (('raw', one), ('png540', self.png(small)), ('png1080', self.png(native)), ('screencap', shot)):
            pixels, image, found = seam.decode(data)
            self.assertEqual((found, pixels == one, np.array_equal(image, small)), (kind, True, True))

    def test_the_state_of_the_phone(self):
        for change in (dict(awake=False), dict(game_foreground=False), dict(display='1080x2220')):
            self.assertEqual(self.refused(frame(), device={**replay_client.DEVICE, **change})['code'], 'phone_state')

    def test_a_special_board_is_refused_with_its_cells(self):
        board = PLAIN.copy()
        board[90:180, 180:270] = np.random.default_rng(3).integers(0, 255, (90, 90, 3), np.uint8)
        refusal = self.refused(frame(board))
        self.assertIn('2,1', refusal['cells'], refusal)

    def test_a_board_with_a_shape_is_refused_with_the_cells_of_the_shape(self):
        """Issue #132: the solver names them by their numbers, row by row, and `cells=2,3,4,9,15` was read as ONE rune, 2,3. The phone marked it, and it is not in the shape. Shapes of recorded boards."""
        for numbers in ((0, 1, 2, 7, 13), (2, 3, 4, 8, 14), (2, 3, 4, 9, 15), (1, 2, 3, 6, 7, 8), (15, 19, 20, 21, 27)):
            with self.subTest(numbers):
                cells = [(n % 6, n // 6) for n in numbers]
                refusal = self.refused(shape(cells))
                self.assertIn('ABORT=puzzle_outline cells=' + ','.join(map(str, numbers)), refusal['text'])
                self.assertEqual((refusal['code'], refusal['phone'], refusal['cells']), ('shape_outline', 'The board shows a shape. Play this turn by hand.', [f'{x},{y}' for x, y in cells]))
        self.assertEqual(core.named('solver_refused:[TOS] ABORT=puzzle_outline_uncertain: Puzzle outline border is partial or ambiguous').cells, [])   # no list: no rune is marked


class Gate(Http):
    def test_plan_then_confirm(self):
        self.app.start(flags={'--first-combos': '3+'}, stage='test')
        plan = self.app.plan(frame(), flags={'--max-moves': '40'})
        self.assertEqual(''.join(plan['board']), turn.PLAIN)
        rows = {r['rule']: (r['value'], r['source']) for r in plan['rules']}
        self.assertEqual(rows['--first-combos'], ('3+', 'the user, this wave'))
        self.assertEqual(rows['--max-moves'], ('40', 'the user, this turn'))
        self.assertNotIn('--combo-policy', rows)
        answer = self.app.confirm(plan['plan'], lambda: frame())
        self.assertTrue(answer['go'])
        self.assertEqual((answer['path'], answer['touch']), (plan['path'], plan['touch']))
        self.assertEqual(plan['touch']['profile'], 'fast-hold')
        self.assertTrue(0 < answer['touch_within_ms'] <= 3000 and abs(answer['touch_within_ms'] + answer['age_ms'] - 3000) <= 2)
        self.assertEqual(self.app.confirm(plan['plan'], lambda: frame())['refused']['code'], 'plan_gone')   # one GO for each plan

    def test_the_default_is_the_combo_policy_of_spin_sh(self):
        self.app.start()
        self.assertIn(dict(rule='--combo-policy', value='auto', source='default of spin.sh'), self.app.plan(frame())['rules'])

    def refuse(self, live, code, again, **fields):
        self.app.start(flags={'--first-combos': '3+'})
        plan = self.app.plan(frame())['plan']
        answer = self.app.confirm(plan, lambda: live, **fields)
        self.assertFalse(answer['go'])
        self.assertEqual((answer['refused']['code'], answer['refused']['again']), (code, again), answer)
        return plan

    def test_a_frame_of_another_board(self):
        plan = self.refuse(frame(other_board()), 'board_changed', 'new_plan')
        self.assertEqual(self.app.confirm(plan, lambda: frame())['refused']['code'], 'plan_gone')

    def test_one_other_pixel_on_the_board(self):
        board = PLAIN.copy()
        board[10, 10] ^= 1
        self.refuse(frame(board), 'board_changed', 'new_plan')

    def test_one_other_rune(self):
        board = PLAIN.copy()
        board[:90, :90] = PLAIN[:90, 90:180]
        self.assertIn('0,0', self.app.confirm(self.start_plan(), lambda: frame(board))['refused']['cells'])

    def start_plan(self):
        self.app.start(flags={'--first-combos': '3+'})
        return self.app.plan(frame())['plan']

    def test_the_planning_frame_again_is_no_live_frame(self):
        self.app.start(flags={'--first-combos': '3+'})
        one = self.capture()
        answer = self.app.confirm(self.app.plan(one)['plan'], lambda: one)
        self.assertEqual((answer['go'], answer['refused']['code'], answer['refused']['again']), (False, 'old_frame', 'fresh_frame'))

    def test_a_stale_frame_by_the_clock_of_the_service(self):
        """The real limit of drag.send_once with the time since the ticket."""
        plan = self.start_plan()

        def late():
            self.clock.forward(3.01)
            return frame()
        for _ in range(core.TRIES - 1):
            answer = self.app.confirm(plan, late)
            self.assertEqual((answer['refused']['code'], answer['refused']['again']), ('capture_too_old', 'fresh_frame'))
            self.assertRegex(answer['refused']['text'], 'exceeds 3.0 s')
        self.assertEqual(self.app.confirm(plan, late)['refused']['again'], 'new_plan')   # the fifth live frame is the last one
        self.assertEqual(self.app.confirm(plan, lambda: frame())['refused']['code'], 'plan_gone')

    def test_the_limit_of_the_age(self):
        """3.0 s, counted from the ticket to the end of the checks: the time that a check takes counts too."""
        for before, during, go in ((2.9, 0.0, True), (3.01, 0.0, False), (0.5, 2.4, True), (0.5, 2.6, False)):
            with self.subTest((before, during)):
                plan, check = self.start_plan(), seam.special_cells.PreTouch.known_marks

                def slow(pre, *a):
                    self.clock.forward(during)   # noqa: B023  (called at once)
                    return check(pre, *a)

                def live():
                    self.clock.forward(before)   # noqa: B023
                    out = bytearray(frame())
                    out[540 * 615 * 3] ^= 1      # a pixel that the check reads outside the board (gate_area.py): the whole check runs
                    return bytes(out)
                with patch.object(seam.special_cells.PreTouch, 'known_marks', slow):
                    answer = self.app.confirm(plan, live)
                self.assertEqual((answer['go'], (answer.get('refused') or {}).get('code')), (go, None if go else 'capture_too_old'), answer)
                if go:
                    self.assertEqual(answer['age_ms'], round((before + during) * 1000))
                    self.assertLessEqual(answer['touch_within_ms'] + answer['age_ms'], 3000)   # rounded down: never more than the limit

    def test_a_late_frame_does_not_end_the_plan(self):
        plan = self.start_plan()
        self.assertEqual(self.app.confirm(plan, lambda: frame(), captured_ms_ago=60000)['refused']['code'], 'capture_too_old')   # older than its ticket, by the stopwatch of the phone
        self.assertTrue(self.app.confirm(plan, lambda: frame())['go'])

    def test_the_ticket(self):
        plan = self.start_plan()
        body = dict(plan=plan, device=replay_client.DEVICE, captured_ms_ago=0)
        self.assertEqual(self.app.post('confirm', dict(body, ticket='0' * 16), [frame()])['refused']['code'], 'ticket')
        ticket = self.app.post('ticket', dict(plan=plan))['ticket']
        self.app.post('ticket', dict(plan=plan))   # a newer one: the old one is dead
        self.assertEqual(self.app.post('confirm', dict(body, ticket=ticket), [frame()])['refused']['code'], 'ticket')

    def test_the_ticket_keeps_the_settle_time(self):
        for passed, waits in ((0.0, 0.8), (0.5, 0.3), (0.8, 0.0), (5.0, 0.0)):
            plan = self.start_plan()
            self.clock.forward(passed)
            before = self.clock.slept
            self.app.post('ticket', dict(plan=plan))
            self.assertAlmostEqual(self.clock.slept - before, waits)

    def test_a_plan_expires(self):
        """180 s from the planning frame, less the time that drag.py keeps for the start of the touch stream."""
        last = drag.ATTEMPT_SECONDS - drag.HEADER_TIMEOUT
        for passed, go in ((last - 0.1, True), (last + 0.1, False), (drag.ATTEMPT_SECONDS + 1, False)):
            plan = self.start_plan()
            self.clock.forward(passed)
            answer = self.app.confirm(plan, lambda: frame())
            self.assertEqual((answer['go'], (answer.get('refused') or {}).get('code')), (go, None if go else 'plan_expired'), passed)

    def test_go_and_end_marks(self):
        board = lambda name: cv2.imread(str(seam.ROOT / 'phone/tools/fixtures/goend-108' / f'{name}.png'))   # noqa: E731
        a, b = board('free-b28-a'), board('free-b28-b')
        self.app.start()
        self.assertEqual(self.app.plan(frame(a))['need']['frames'], 5)
        plan = self.app.plan(*(frame(x) for x in (a, b, a, b, a)))
        self.assertEqual((plan['path'][0], plan['path'][-1]), ('0,0', '5,4'))
        self.assertIn(dict(rule='--start', value='0,0', source='read from the frame'), plan['rules'])
        self.assertTrue(self.app.confirm(plan['plan'], lambda: frame(b))['go'])
        plan = self.app.plan(*(frame(x) for x in (a, b, a, b, a)), wave_step=dict(step='same'))
        self.assertEqual(self.app.confirm(plan['plan'], lambda: frame(PLAIN))['refused']['code'], 'board_changed')

    def test_another_plan_for_the_same_board(self):
        self.app.start(flags={'--first-combos': '3+'})
        plans = [self.app.plan(frame())]
        for _ in range(3):
            plans.append(self.app.plan(frame=plans[0]['frame_ids'][0], exclude=[p['plan'] for p in plans]))
            self.assertIn('plan', plans[-1], plans[-1])
            self.assertGreaterEqual(plans[-1]['first_batch']['combos'], 3)
        self.assertEqual(len({p['path'][-1] for p in plans}), 4)
        self.assertIn(dict(rule='--no-end-cell', value='+'.join(p['path'][-1] for p in plans[:3]), source='another plan: not the end cell of an earlier one'), plans[3]['rules'])
        self.assertTrue(self.app.confirm(plans[-1]['plan'], lambda: frame())['go'])   # the gate is the same

    def test_no_other_plan_keeps_the_earlier_one(self):
        self.app.start(flags={'--first-combos': '3+', '--end': '0,0'})
        plan = self.app.plan(frame())
        self.assertIn('plan', plan, plan)
        self.assertEqual(self.app.plan(frame=plan['frame_ids'][0], exclude=[plan['plan']])['refused']['code'], 'no_alternative')
        self.assertTrue(self.app.confirm(plan['plan'], lambda: frame())['go'])

    def test_another_plan_needs_an_earlier_one_of_this_board(self):
        self.app.start(flags={'--first-combos': '3+'})
        plan = self.app.plan(frame())['plan']
        self.assertEqual(self.app.plan(frame(other_board()), exclude=[plan])['refused']['code'], 'plan_gone')
        self.assertEqual(self.app.plan(frame(), exclude=['0' * 16])['refused']['code'], 'plan_gone')
        self.auto()
        plan = self.app.plan(raw(filled(80)))['plan']
        self.assertEqual(self.app.plan(raw(filled(80)), exclude=[plan])['refused']['code'], 'preview_only')

    def test_the_two_speeds(self):
        """Nothing here reads a measured time (work order 138, point 10; work order 126, new issue 7: on a machine at 100 percent `cut_by_time` was true, and an older form of this test
        asserted it): the name of the speed, the name of the search that ran, the limit that the option names, and the options that the solver got. The search itself has a fixed number of states."""
        job = nodepool._job

        def few(cmd, args, data):   # the solver gets a fixed number of states in the place of its seconds: the plan is the same on a busy machine
            return job(cmd, [a for a in args if not a.startswith('--search-ms=')] + list(FEW) if '--spin-frame' in args else args, data)
        with patch.dict(self.bridge.speeds, core.SPEEDS), patch.object(nodepool, '_job', few):   # what server.py starts: `full` gives the solver no search option, as spin.sh
            for fields, ran, wanted in (({}, 'full', []), (dict(speed='fast'), 'fast', ['--search-ms=2000'])):
                self.assertEqual(self.app.start(flags={'--first-combos': '3+'}, **fields), None)
                search = self.app.plan(frame())['search']   # `cut_by_time` compares the seconds of the real search: test_a_search_that_its_time_ended has it
                self.assertEqual((search['speed'], search['ran'], search['limit_ms']), (ran, ran, 2000 if wanted else 8000), search)
                self.assertEqual([o for o in self.bridge.seam.pool.last_search if o.startswith('--search')], wanted)
        with self.assertRaisesRegex(ValueError, '^400 '):
            self.app.start(speed='slow')

    def test_a_second_search_when_the_fast_one_finds_nothing(self):
        with patch.dict(self.bridge.speeds, fast=(('--search-ms=0', '--search-states=1'), ('--search-ms=0', '--search-states=2'))):
            self.app.start(flags={'--first-combos': '9+'}, speed='fast')
            answer = self.app.plan(frame())
        self.assertEqual((answer['refused']['code'], answer['search']['ran']), ('no_plan', 'full after fast'))
        self.assertTrue((self.session.folder / 't002.log').is_file())
        self.assertIn('--search-states=2', self.bridge.seam.pool.last_search)

    def test_no_second_search_for_l_shapes_when_the_first_one_looked_at_all(self):
        """Issue #155, L2: no route of two steps makes an L here. The first search ends by itself (`finished=all_rungs`), so the second one is the same search: the owner waited 4.5 to 7.1 s for the two. A search that its
        budget ended is followed by the second one, as before."""
        flags = {'--l-groups': '1', '--max-moves': '2'}
        for first, ran, logs in ((('--search-ms=0',), 'fast', ['t001.log']), (('--search-ms=0', '--search-states=50'), 'full after fast', ['t001.log', 't002.log'])):
            with self.subTest(first), patch.dict(self.bridge.speeds, fast=(first, ('--search-ms=0', '--search-states=60'))):
                self.app.start(flags=flags, speed='fast')
                answer = self.app.plan(frame())
                self.assertEqual((answer['refused']['code'], answer['search']['ran'], sorted(p.name for p in self.session.folder.glob('t*.log'))), ('no_plan', ran, logs), answer)
                self.assertIn('finished=all_rungs' if ran == 'fast' else 'stopped_by=states', (self.session.folder / 't001.log').read_text(encoding='utf-8'))

    def test_the_words_when_the_time_ended_the_search(self):
        """Issue #151 (review 168B, L2): `No path meets the rules of this wave.` also came when the time ended the search, and that says nothing about the rules."""
        for search, phone in ((('--search-ms=1',), 'No path found in the time. Tap Plan again.'), (('--search-ms=0', '--search-states=1'), core.PHONE['no_plan'])):
            with self.subTest(search), patch.dict(self.bridge.speeds, full=(search, None)):
                self.app.start(flags={'--first-combos': '8+'})   # as many as the runes of the gallery board allow: 9 is refused by count
                refused = self.app.plan(frame())['refused']
                self.assertEqual((refused['code'], refused['phone'], refused['again']), ('no_plan', phone, 'look'), refused)
        proven = 'solver_refused:[TOS] ABORT=total-combos-infeasible at most 8 combo(s) on this board, required >=9 (no touch sent)'   # a reason that the solver has proven keeps its own words
        self.assertIn('8 at most', core.Refusal('no_plan', proven, why=core.Why('no_plan_time', proven)).answer()['phone'])

    def test_a_search_that_its_time_ended(self):
        cut = lambda text, ms, seconds: core.Bridge._cut(text, [f'--search-ms={ms}'] if ms is not None else [], seconds)['cut_by_time']   # noqa: E731
        self.assertTrue(cut('[TOS] LADDER_WORK states=1 of 9 ms=8001 stopped_by=time result=found', 9000, 1))
        self.assertTrue(cut('reason=NOT_FOUND after ladder to beam=300 maxPath=60 (time cap used, 0 of 7 rungs ran)', 9000, 1))
        self.assertTrue(cut('', 2000, 2.1) and cut('', None, 8.1))
        self.assertFalse(cut('', 2000, 1.9) or cut('', None, 7.9) or cut('', 0, 30) or cut('stopped_by=states', 2000, 1))

    def test_a_kept_frame_has_an_age_limit(self):
        self.app.start(flags={'--first-combos': '3+'})
        name = self.app.plan(frame())['frame_ids'][0]
        self.clock.forward(120)
        self.assertIn('plan', self.app.plan(frame=name))
        self.clock.forward(61)
        self.assertEqual(self.app.plan(frame=name)['refused']['code'], 'frame_gone')

    def test_the_run_folder_can_be_replayed_and_has_no_token(self):
        plan = self.go(frame(), frame()) if self.app.start(flags={'--first-combos': '3+'}) is None else None
        self.app.result(plan, None, touch='not_sent')
        folder = self.session.folder
        self.app.post('session/stop', {})
        (t,) = replay_session.parse_actions(folder)
        self.assertEqual((t.name, t.options, t.live_exit, t.gate['exit']), ('t001', ['--first-combos=3+'], 1, 1))
        self.assertTrue((folder / t.gate['id']).is_file() and (folder / t.ref).is_file())
        for path in folder.rglob('*'):
            if path.is_file():
                self.assertNotIn(self.service.token.encode(), path.read_bytes(), path.name)
        with self.assertRaisesRegex(ValueError, '^400 '):
            self.app.plan(frame())   # the session has ended


class SlowMachine(Http):
    """Work order 130 (issue #84): Gate.test_another_plan_for_the_same_board failed once at 83 percent load: its real checks took longer than the 3.0 s of the real clock."""

    def slow(self, seconds):
        """Each search of the solver takes SECONDS on the clock of the service."""
        real = nodepool.Pool._once

        def once(pool, cmd, data, timeout, take):
            if take:
                self.clock.forward(seconds)
            return real(pool, cmd, data, timeout, take)
        return patch.object(nodepool.Pool, '_once', once)

    def test_another_plan_for_the_same_board(self):
        began = self.clock.now
        with self.slow(20):
            Gate.test_another_plan_for_the_same_board(self)
        self.assertGreaterEqual(self.clock.now - began, 80)   # four searches

    def test_the_time_of_the_searches_counts_for_the_planning_frame(self):
        """The other side: with a slower solver the frame of the first plan is too old for a fourth one (180 s), however fast the test ran."""
        self.app.start(flags={'--first-combos': '3+'})
        with self.slow(61):
            plans = [self.app.plan(frame())]
            for _ in range(2):
                plans.append(self.app.plan(frame=plans[0]['frame_ids'][0], exclude=[p['plan'] for p in plans]))
                self.assertIn('plan', plans[-1], plans[-1])
            self.assertEqual(self.app.plan(frame=plans[0]['frame_ids'][0], exclude=[p['plan'] for p in plans])['refused']['code'], 'frame_gone')

    def test_the_service_that_runs_has_the_steady_clock(self):
        """server.py names no clock, so its Bridge has the real one; and a rule cannot ask another one (test_clock.py reads the source)."""
        with patch.object(seam.Seam, 'install', lambda s: s), patch.object(nodepool, 'Pool'):
            bridge = core.Bridge(self.tmp.name, warm=False)
        self.assertIsInstance(bridge.clock, clocks.Steady)
        self.assertIs(bridge.seam.service_clock, bridge.clock)
        self.assertIsNot(clocks.Steady.monotonic, time.monotonic)   # the clock of this test class jumps
        a, b = bridge.clock.monotonic(), bridge.clock.monotonic()
        self.assertTrue(0 <= b - a < 60)


class Answers(Http):
    """The saved answers are read once, the check of the planning frame is done once: both again when a file changed."""

    def setUp(self):
        super().setUp()
        import known_states
        self.review = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'review'
        self.review.mkdir()
        self.enterContext(patch.object(known_states, 'REVIEW', self.review))
        self.known = known_states

    def test_the_store_is_read_again_when_a_file_changed(self):
        store, made = self.bridge.seam.answers, []
        real = store.real
        with patch.object(store, 'real', lambda *a, **k: made.append(1) or real(*a, **k)):
            for _ in range(3):
                self.known.KnownStates(self.review)
            self.assertEqual(len(made), 1)
            (self.review / 'learn-hold.json').write_text('{}', encoding='utf-8')
            self.known.KnownStates(self.review)
            self.known.KnownStates(self.review)
            self.assertEqual(len(made), 2)
            self.known.KnownStates(self.review, serial='emulator-5554')   # another device class: its own answers
            self.assertEqual(len(made), 3)

    def preflights(self, between):
        self.app.start(flags={'--first-combos': '3+'})
        plan = self.app.plan(frame())['plan']
        between()
        ran = []
        real = seam.special_cells.PreTouch.preflight
        with patch.object(seam.special_cells.PreTouch, 'preflight', lambda pre: ran.append(1) or real(pre)):
            self.assertTrue(self.app.confirm(plan, lambda: frame())['go'])
        return len(ran)

    def test_the_planning_frame_is_judged_once_and_again_after_a_new_answer(self):
        self.assertEqual(self.preflights(lambda: None), 0)
        self.assertEqual(self.preflights(lambda: (self.review / 'labels.csv').write_text('', encoding='utf-8')), 1)

    def test_each_live_frame_starts_from_the_planning_frame(self):
        self.app.start(flags={'--first-combos': '3+'})
        plan = self.app.plan(frame())['plan']
        kept = self.session.plan['call']['kept']['pre']
        before = {k: repr(v) for k, v in vars(kept).items() if isinstance(v, (set, dict, list))}
        self.bridge.seam._again(kept).notes.append('x')
        self.bridge.seam._again(kept).position_colours[0, 0] = {'w'}
        self.assertEqual({k: repr(v) for k, v in vars(kept).items() if isinstance(v, (set, dict, list))}, before)
        self.assertTrue(self.app.confirm(plan, lambda: frame())['go'])


class AutoWave(Http):
    def played(self, after):
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80)))
        return plan, self.judged(plan, after)

    def test_same_wave_and_a_lower_bar_go_on_with_the_result_frame(self):
        plan, answer = self.played(after := raw(filled(60), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['settled'], answer['auto']), ('same', 'same', True, dict(may_continue=True, reason=None)), answer)
        following = self.app.plan(frame=answer['frame_ids'][0])
        self.assertIn('plan', following, following)
        self.assertNotEqual(following['plan'], plan)
        self.assertTrue(self.app.confirm(following['plan'], lambda: after)['go'])   # the first picture after the move again, in a new capture: nothing has moved since then (work order 176)

    def stopped(self, answer):
        self.assertFalse(answer['auto']['may_continue'], answer)
        # work order 138, point 11: after an ended bar the refusal is the question about the enemy, before the stop of auto-wave
        self.assertEqual(self.app.plan(raw(filled(60), other_board()))['refused']['code'],
                         'wave_step' if answer.get('wave') == 'changed' else 'hp_bar_ended' if answer.get('sub_wave') == 'ended' else 'wave_unsure' if answer.get('wave') == 'unknown' else 'auto_stopped')   # review 138, M1
        self.assertIn('plan', self.app.plan(raw(filled(60), other_board()), wave_step=dict(step='next', icon_read=self.session.icon_now)))   # the step of the user starts it again
        return answer

    def test_a_changed_wave_stops(self):
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80)))
        answer = self.after(plan, frame(other_board(), bars='one_a100', art=200))
        self.assertEqual(answer['wave'], 'changed')
        self.assertIn('the wave is changed', answer['auto']['reason'])
        self.stopped(answer)

    def test_an_unreadable_bar_stops(self):
        _, answer = self.played(frame(other_board(), bars=None))
        self.assertEqual((answer['wave'], answer['sub_wave']), ('unknown', 'unknown'))
        self.stopped(answer)

    def test_a_bar_that_ended_stops(self):
        _, answer = self.played(raw(filled(99), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']['code']), ('unknown', 'ended', 'bar_ended'))   # work order 138: after an ended bar the wave is never `same`
        self.stopped(answer)

    def test_every_bar_of_a_two_bar_enemy(self):
        """Work order 126 (issue #80): the upper bar is the active one. It may fall; when it is gone a sub-wave ended; a damaged upper bar is never a new wave; a bar that is not readable is unknown."""
        def played(before, after, **look):
            self.auto()
            plan = self.go(frame(bars=before), frame(bars=before))
            return self.judged(plan, frame(other_board(), bars=after, **look))
        answer = played('two_a81', 'two_a40')
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['enemy_hp'], answer['auto']['may_continue']), ('same', 'same', '40%+100%', True), answer)
        answer = played('two_a11', 'one_a100')
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['signal']), ('unknown', 'ended', 'wave_changed=no bar_changed=yes sub_wave=ended wave_seen=1'), answer)   # the signal is the line of the tools
        self.assertIn('the upper bar of a two-bar enemy is gone', answer['auto']['reason'])
        answer = played('two_a81', 'two_a40', art=200)   # an effect round the boss: the lower bar is full, the old signal said `changed`
        self.assertEqual((answer['wave'], answer['sub_wave']), ('unknown', 'same'), answer)
        self.assertIn('a bar is damaged', answer['auto']['reason'])
        for hidden in (None, 'glow_right'):   # no bar on the frame; two bars at other places behind a glow
            answer = played('two_a81', hidden)
            self.assertEqual(answer['sub_wave'], 'unknown', answer)
            self.assertFalse(answer['auto']['may_continue'])
        answer = played('two_a81', 'two_b100', art=200)   # two full bars and another picture
        self.assertEqual(answer['wave'], 'changed', answer)

    def test_a_board_that_did_not_change_stops(self):
        _, answer = self.played(raw(filled(60)))
        self.assertIn('did not change', answer['auto']['reason'])

    def test_the_text_of_the_screen_stops_the_next_plan(self):
        for screen, why in ((dict(hp=(300, 1000)), 'below 35 percent'), (dict(hp=None), 'no battle screen'), (dict(dialog=['ok']), 'no battle screen'), (dict(transition=True), 'no battle screen')):
            with self.subTest(why):
                type(self).screen = {}
                self.auto()
                plan = self.go(raw(filled(80)), raw(filled(80)))
                type(self).screen = screen
                self.assertTrue(self.after(plan, raw(filled(60), other_board()))['auto']['may_continue'])
                refused = self.app.plan(raw(filled(60), other_board()))['refused']
                self.assertEqual(refused['code'], 'auto_stopped')
                self.assertIn(why, refused['text'])
                self.assertIsNone(self.session.plan)

    def test_the_first_plan_needs_a_bar_that_can_be_read(self):
        self.auto()
        self.assertEqual(self.app.plan(frame(bars=None))['need']['code'], 'bar_hidden')
        self.assertEqual(self.app.plan(*(frame(bars=None) for _ in range(3)))['refused']['code'], 'enemy_bar_unreadable')

    def test_any_refusal_stops(self):
        self.auto()
        plan = self.app.plan(raw(filled(80)))['plan']
        self.assertFalse(self.app.confirm(plan, lambda: raw(filled(80), other_board()))['auto']['may_continue'])
        self.assertEqual(self.app.plan(raw(filled(80)))['refused']['code'], 'auto_stopped')

    def test_the_wave_can_change_between_the_result_and_the_next_plan(self):
        _, answer = self.played(raw(filled(60), other_board()))
        self.assertTrue(answer['auto']['may_continue'])
        self.assertEqual(self.app.plan(frame(other_board(), bars='one_a100', art=200))['refused']['code'], 'wave_not_same')

    def test_the_wave_can_change_before_the_confirm(self):
        self.auto()
        plan = self.app.plan(raw(filled(80)))['plan']
        self.assertEqual(self.app.confirm(plan, lambda: raw(filled(95)))['refused']['code'], 'wave_not_same')

    def test_a_bar_that_rose_between_two_captures_stops(self):
        """Review 126 (Low): core._still reads the HP-bar answer of two captures with no move between. A bar that rose without being full is no new wave and no next bar for the wave
        signal (`no`, bar_changed false): only the HP-bar answer `unknown` refuses it, before the confirm and before the next plan."""
        self.auto()
        plan = self.app.plan(raw(filled(60)))['plan']
        refused = self.app.confirm(plan, lambda: raw(filled(75)))['refused']
        self.assertEqual(refused['code'], 'wave_not_same', refused)
        self.assertIn('wave no: ', refused['text'])
        self.assertIn('HP bar unknown: an enemy HP bar rose', refused['text'])
        _, answer = self.played(raw(filled(60), other_board()))
        self.assertTrue(answer['auto']['may_continue'], answer)
        refused = self.app.plan(raw(filled(75), other_board()))['refused']   # the planning frame against the settled frame after the move
        self.assertEqual(refused['code'], 'wave_not_same', refused)
        self.assertIn('HP bar unknown: an enemy HP bar rose', refused['text'])

    def test_no_plan_before_the_result(self):
        self.auto()
        self.go(raw(filled(80)), raw(filled(80)))
        self.assertEqual(self.app.plan(raw(filled(60), other_board()))['refused']['code'], 'result_missing')

    def test_an_icon_that_the_flags_do_not_cover_stops(self):
        self.app.start(mode='auto-wave')
        self.assertEqual(self.app.plan(raw(filled(80)))['refused']['code'], 'enemy_rule')

    def test_flags_of_one_turn_are_refused(self):
        self.auto()
        self.assertEqual(self.app.plan(raw(filled(80)), flags={'--first-combos': '3+'})['refused']['code'], 'auto_flags')

    def test_not_sent_and_uncertain(self):
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80)))
        self.assertFalse(self.app.result(plan, None, touch='not_sent')['auto']['may_continue'])
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80)))
        self.app.result(plan, raw(filled(60), other_board()), touch='uncertain')
        self.clock.forward(1.5)
        self.assertIn('not sure', self.app.result(plan, raw(filled(60), other_board()), touch='uncertain')['auto']['reason'])

    def test_the_measured_time_of_the_move(self):
        for took, may in ((lambda ms: None, False), (lambda ms: ms, True), (lambda ms: ms + 100, True), (lambda ms: ms - 30, False), (lambda ms: 4851, False)):
            self.auto()
            plan = self.go(raw(filled(80)), raw(filled(80)))
            self.assertEqual(self.session.move['plan']['limit_ms'], 4850)   # 5 s of move time less 150 ms (route_limit)
            self.app.touch_ms = took(self.session.move['plan']['touch']['ms'])
            answer = self.after(plan, raw(filled(60), other_board()))
            self.assertEqual(answer['auto']['may_continue'], may, answer)
            if not may:
                self.assertRegex(answer['auto']['reason'], 'how long the move took|the move took')

    def test_a_fault_of_the_service_is_no_go(self):
        self.auto()
        plan = self.app.plan(raw(filled(80)))['plan']
        with patch.object(self.bridge.seam, 'execute', side_effect=RuntimeError('fault')), contextlib.redirect_stderr(None):
            with self.assertRaisesRegex(ValueError, '^500 '):
                self.app.confirm(plan, lambda: raw(filled(80)))
        self.assertEqual(self.app.plan(raw(filled(80)))['refused']['code'], 'auto_stopped')


class Looks(Http):
    """Work order 130 (issue #82): what stopped auto-wave although the enemy was the same. Another capture where something hides the enemy, with a bound; the HP bars behind a shield ring; and every
    real change still stops. Review 130 round 1: no second reading (the digits of the counts, the skill icon) makes `the same wave` out of another answer of the rule."""

    def shot(self, percent, board=PLAIN, **look):
        return raw(filled(percent, **look), board)

    def move(self, before=80, **look):
        """An auto-wave session in which one move was sent."""
        first = self.shot(before, **look)
        self.auto(first)
        return self.go(self.shot(before, **look), self.shot(before, **look))

    def hidden(self, board=None):
        return frame(other_board() if board is None else board, bars=None)

    def log(self):
        return (self.session.folder / 'actions.log').read_text(encoding='utf-8')

    # ---- result
    def test_a_bar_that_is_hidden_on_one_capture(self):
        plan = self.move()
        answer = self.after(plan, self.hidden())
        self.assertEqual((answer['settled'], answer['wave'], answer['sub_wave'], answer['board_changed'], answer['again_ms']), (False, 'unknown', 'unknown', None, 400), answer)
        self.assertEqual({k: answer['again'][k] for k in ('code', 'after_ms', 'try', 'of')}, dict(code='bar_hidden', after_ms=400, of=3, **{'try': 1}))
        self.assertEqual((answer['auto']['may_continue'], answer['auto']['code'], answer['auto']['phone']), (False, 'bar_hidden', answer['again']['phone']))
        self.assertEqual(self.app.plan(self.shot(60, other_board()))['refused']['code'], 'result_missing')   # the move is not judged: no plan
        plan = self.move()
        self.after(plan, self.hidden())
        self.clock.forward(0.4)
        answer = self.app.result(plan, self.shot(60, other_board()))
        self.assertEqual((answer['settled'], answer['wave'], answer['sub_wave'], answer['auto']), (True, 'same', 'same', dict(may_continue=True, reason=None)), answer)
        self.assertIn('looks again (1): bar_hidden', self.log())
        self.assertIn('plan', self.app.plan(frame=answer['frame_ids'][-1]))

    def test_three_more_captures_and_no_more(self):
        plan, seen = self.move(), []
        answer = self.after(plan, self.hidden())
        while 'again' in answer:
            seen.append((answer['again']['try'], answer['again']['of']))
            self.clock.forward(0.4)
            answer = self.app.result(plan, self.hidden())
        self.assertEqual(seen, [(1, 3), (2, 3), (3, 3)])
        self.assertEqual((answer['settled'], answer['wave'], answer['sub_wave'], answer['auto']['code']), (True, 'unknown', 'unknown', 'bar_unreadable'), answer)
        self.assertEqual(self.app.plan(self.shot(60, other_board()))['refused']['code'], 'wave_unsure')   # review 138, M1: the question about the enemy, before the stop of auto-wave (as `hp_bar_ended`)

    def test_a_real_change_behind_a_hidden_capture_still_stops(self):
        for after, wave, sub, code in ((lambda: frame(other_board(), bars='one_a100', art=200), 'changed', 'ended', 'wave_changed'), (lambda: self.shot(99, other_board()), 'unknown', 'ended', 'bar_ended'),
                                       (lambda: self.shot(80, other_board(), art=200), 'unknown', 'same', 'picture_moved')):
            with self.subTest(code):
                plan = self.move()
                self.assertEqual(self.after(plan, self.hidden())['again']['code'], 'bar_hidden')
                for _ in range(4):   # an enemy picture that moves is looked at again too
                    self.clock.forward(0.4)
                    answer = self.app.result(plan, after())
                    if 'again' not in answer:
                        break
                self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']['may_continue'], answer['auto']['code']), (wave, sub, False, code), answer)

    def test_a_board_that_moves_between_two_captures_starts_the_settling_again(self):
        plan = self.move()
        self.assertEqual(self.after(plan, self.hidden())['again']['try'], 1)
        self.clock.forward(0.4)
        answer = self.app.result(plan, self.shot(60, other_board(2)))   # the enemy turned some runes: readable, but the board is not still
        self.assertEqual((answer['settled'], answer['again']), (False, dict(code='board_moves', phone=wave_look.AGAIN['board_moves'][2], after_ms=1050)), answer)
        self.clock.forward(1.05)
        answer = self.app.result(plan, self.hidden(other_board(2)))
        self.assertEqual(answer['again']['try'], 2)   # the number of tries goes on
        self.clock.forward(0.4)
        self.assertTrue(self.app.result(plan, self.shot(60, other_board(2)))['auto']['may_continue'])

    def test_no_look_that_cannot_help(self):
        self.app.start()   # preview: the bar was hidden before the move too, so nothing that comes later can be compared with it
        plan = self.go(self.hidden(PLAIN), self.hidden(PLAIN))
        answer = self.after(plan, self.shot(60, other_board()))
        self.assertEqual((answer['settled'], answer['sub_wave'], answer.get('again')), (True, 'unknown', None), answer)
        plan = self.move()   # the board did not change: no proof that the move was played, whatever the enemy shows
        answer = self.after(plan, self.hidden(PLAIN))
        self.assertEqual((answer['settled'], answer['board_changed'], answer.get('again')), (True, False, None), answer)
        plan = self.move(100)   # a full bar before and after the move: a move without damage and the next bar look the same on every capture
        answer = self.after(plan, self.shot(100, other_board()))
        self.assertEqual((answer.get('again'), answer['sub_wave'], answer['auto']['code']), (None, 'unknown', 'no_damage'), answer)
        plan = self.move()   # 30 s after the move the service decides with what it has
        self.assertFalse(self.app.result(plan, self.hidden())['settled'])
        self.clock.forward(31)
        answer = self.app.result(plan, self.hidden())
        self.assertEqual((answer['settled'], answer.get('again')), (True, None), answer)

    def test_one_of_two_bars_is_hidden(self):
        """A heart in front of one enemy reads as `one enemy less` (preset-run/s4/b x3): the captures that follow decide."""
        def two(first, second):
            out = drag.raw_frame(frame(bars=None)).copy()
            bar = cv2.imread(str(FIX / 'wo117' / 'bars-one_a100.png'))
            x0, x1, _ = enemy.hp_bars(filled(100))[0]
            for left, percent in ((60, first), (300, second)):
                if percent is None:
                    continue
                piece = np.hstack([bar[:, :x0 - 88 + 60], bar[:, x1 - 88 - 60:]])   # the two ends of the real bar with 120 columns between them
                piece[23:27, x0 - 88 + round(120 * percent / 100):x0 - 88 + 120] = (12, 13, 12)
                out[424:458, left - 40:left - 40 + piece.shape[1]] = piece
            return out
        self.assertEqual([p for _, _, p in enemy.hp_bars(two(50, 80))], [50, 80])
        for after, wanted in ((two(50, 60), 'same'), (two(None, 60), 'ended')):
            self.auto(raw(two(50, 80)))
            plan = self.go(raw(two(50, 80)), raw(two(50, 80)))
            answer = self.after(plan, raw(two(None, 60), other_board()))
            self.assertEqual(answer['again']['code'], 'bar_hidden', answer)
            while 'again' in answer:
                self.clock.forward(0.4)
                answer = self.app.result(plan, raw(after, other_board()))
            self.assertEqual((answer['sub_wave'], answer['auto']['may_continue']), (wanted, wanted == 'same'), answer)

    # ---- plan
    def test_the_first_capture_that_shows_the_bar_is_the_planning_frame(self):
        self.auto()
        need = self.app.plan(self.hidden(PLAIN))
        self.assertEqual((need['need']['frames'], need['need']['gap_ms'], need['need']['code'], need['auto']['may_continue']), (3, 400, 'bar_hidden', True), need)
        self.assertEqual(need['need']['phone'], wave_look.AGAIN['bar_hidden'][2])
        plan = self.app.plan(self.hidden(PLAIN), self.shot(80), self.hidden(PLAIN))
        self.assertIn('plan', plan, plan)
        self.assertEqual(plan['enemy_hp'], '80%')
        newest = max(shot.stamp for shot in next(iter(self.session.kept.values()))[0])
        self.assertEqual(self.session.plan['stamp'], newest)   # the live frame must be younger than the newest of the three
        self.assertTrue(self.app.confirm(plan['plan'], lambda: self.shot(80))['go'])

    def test_one_round_of_captures_for_each_plan(self):
        self.auto()
        self.assertIn('need', self.app.plan(self.hidden(PLAIN)))
        self.assertEqual(self.app.plan(self.hidden(PLAIN))['refused']['code'], 'enemy_bar_unreadable')   # an app that sends one frame again and again gets no second round
        self.auto()
        self.assertIn('need', self.app.plan(self.hidden(PLAIN)))
        self.assertIn('plan', self.app.plan(self.shot(80)))
        self.assertIn('need', self.app.plan(self.hidden(PLAIN)))   # the next plan has its own round

    def test_another_enemy_among_the_captures_is_refused(self):
        self.auto()
        plan = self.go(self.shot(80), self.shot(80))
        self.assertTrue(self.after(plan, self.shot(60, other_board()))['auto']['may_continue'])
        self.assertIn('need', self.app.plan(self.hidden()))
        answer = self.app.plan(self.hidden(), frame(other_board(), bars='one_a100', art=200), self.shot(60, other_board()))   # the last one would pass by itself
        self.assertEqual((answer['refused']['code'], answer['auto']['may_continue']), ('wave_not_same', False), answer)

    def test_a_heart_in_front_of_one_end_of_the_bar(self):
        """Issue #130: the rest of the full bar has a number too, at another place. The live picture then showed `another line-up`, and auto-wave stopped at the same enemy."""
        self.assertEqual([enemy.hp_stack(drag.raw_frame(heart(covered))) for covered in (True, False)], [[(235, 313, 100, None)], [(228, 313, 100, None)]])
        self.auto(heart())
        need = self.app.plan(heart())
        self.assertEqual((need['need']['code'], need['need']['phone'], need['need']['frames'], need['auto']['may_continue']), ('bar_hidden', wave_look.AGAIN['bar_hidden'][2], 3, True), need)
        plan = self.app.plan(heart(), heart(False), heart())
        self.assertIn('plan', plan, plan)
        self.assertEqual(enemy.hp_stack(self.session.plan['frame']), [(228, 313, 100, None)])
        self.assertEqual(self.app.confirm(plan['plan'], lambda: heart())['again']['code'], 'bar_hidden')   # the heart on the live picture: as before (work order 130)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: heart(False))['go'])

    def test_a_heart_never_makes_another_enemy_the_same_one(self):
        """The three pictures after the wish: another enemy, an enemy that died (the count), the heart again. The first picture is planned, and the live picture with the whole bar stops auto-wave as before. A bar
        that stands whole on the first picture gets no question."""
        look = dict(count=(1, 250))
        for name, new in (('another enemy', dict(art=200, **look)), ('an enemy died', dict(count=(1, 375))), ('the heart again', None)):
            with self.subTest(name):
                self.auto(heart(**look))
                self.assertIn('need', self.app.plan(heart(**look)))
                plan = self.app.plan(*(heart(new is None, **(new or look)) for _ in range(3)))
                self.assertEqual(enemy.hp_stack(self.session.plan['frame']), [(235, 313, 100, None)])
                answer = self.app.confirm(plan['plan'], lambda: heart(False, **(new or look)))   # noqa: B023
                self.assertEqual((answer['go'], answer['refused']['code'], answer.get('again'), answer['auto']['may_continue']), (False, 'wave_not_same', None, False), answer)
        self.auto(heart())
        self.assertIn('plan', self.app.plan(heart(False)))
        self.app.start()   # preview: the owner looks at the path, as before
        self.assertIn('plan', self.app.plan(heart()))

    # ---- confirm
    def test_another_live_frame_when_the_enemy_is_hidden(self):
        self.auto()
        plan = self.app.plan(self.shot(80))['plan']
        answer = self.app.confirm(plan, lambda: self.hidden(PLAIN))
        self.assertEqual((answer['go'], answer['refused']['code'], answer['refused']['again']), (False, 'wave_not_same', 'fresh_frame'), answer)
        self.assertEqual({k: answer['again'][k] for k in ('code', 'after_ms', 'try', 'of')}, dict(code='bar_hidden', after_ms=400, of=core.TRIES, **{'try': 1}))
        self.assertFalse(answer['auto']['may_continue'])
        answer = self.app.confirm(plan, lambda: self.shot(80))
        self.assertTrue(answer['go'], answer)
        answer = self.after(plan, self.shot(60, other_board()))
        self.assertEqual(answer['auto'], dict(may_continue=True, reason=None), answer)

    def test_only_the_next_live_frame_of_the_same_plan_opens_auto_again(self):
        self.auto()
        old = self.app.plan(self.shot(80))['plan']
        self.app.confirm(old, lambda: self.hidden(PLAIN))
        self.assertEqual(self.app.plan(self.shot(80))['refused']['code'], 'auto_stopped')   # every other way is closed, as after each refusal
        self.assertEqual(self.app.confirm(old, lambda: self.shot(80))['refused']['code'], 'plan_gone')
        for wrong in (dict(device=dict(replay_client.DEVICE, awake=False)), dict(ticket='0' * 16)):   # the live frame that was asked for has another fault: auto stays closed
            self.auto()
            plan = self.app.plan(self.shot(80))['plan']
            self.app.confirm(plan, lambda: self.hidden(PLAIN))
            answer = self.app.confirm(plan, lambda: self.shot(80), **wrong)
            self.assertEqual((answer['go'], answer.get('again')), (False, None), answer)
            self.assertIn(self.app.confirm(plan, lambda: self.shot(80))['refused']['code'], ('auto_stopped', 'plan_gone'))
        self.auto()   # another call is refused between the two live frames
        plan = self.app.plan(self.shot(80))['plan']
        self.assertIn('again', self.app.confirm(plan, lambda: self.hidden(PLAIN)))
        self.assertEqual(self.app.result('0' * 16, self.shot(60, other_board()))['refused']['code'], 'plan_gone')
        self.assertEqual(self.app.confirm(plan, lambda: self.shot(80))['refused']['code'], 'auto_stopped')

    def test_five_live_frames_and_no_more(self):
        self.auto()
        plan = self.app.plan(self.shot(80))['plan']
        for n in range(1, core.TRIES):
            self.assertEqual(self.app.confirm(plan, lambda: self.hidden(PLAIN))['again']['try'], n)
        answer = self.app.confirm(plan, lambda: self.hidden(PLAIN))
        self.assertEqual((answer['refused']['again'], answer.get('again'), answer['auto']['may_continue']), ('new_plan', None, False), answer)
        self.assertEqual(self.app.confirm(plan, lambda: self.shot(80))['refused']['code'], 'plan_gone')

    def test_a_live_frame_with_another_enemy_ends_the_plan(self):
        for live in (lambda: frame(bars='one_a100', art=200), lambda: self.shot(95)):
            self.auto()
            plan = self.app.plan(self.shot(80))['plan']
            answer = self.app.confirm(plan, live)
            self.assertEqual((answer['refused']['code'], answer['refused']['again'], answer.get('again')), ('wave_not_same', 'look', None), answer)
            self.assertEqual(self.app.confirm(plan, lambda: self.shot(80))['refused']['code'], 'plan_gone')

    def test_the_age_rule_holds_for_every_live_frame(self):
        """A live frame that is more than 3.0 s old when its checks end gets no GO, also in the place of a hidden one. The delay of the PC says nothing about the game: the next live frame, with its own
        ticket, may still open auto-wave. A picture from before its ticket is another thing: something is wrong with the capture, and auto-wave stops."""
        def late():
            self.clock.forward(3.01)
            return self.shot(80)
        self.auto()
        plan = self.app.plan(self.shot(80))['plan']
        self.app.confirm(plan, lambda: self.hidden(PLAIN))
        answer = self.app.confirm(plan, late)
        self.assertEqual((answer['go'], answer['refused']['code'], answer['refused']['again'], answer['auto']['may_continue']), (False, 'capture_too_old', 'fresh_frame', False), answer)
        self.assertEqual({k: answer['again'][k] for k in ('code', 'after_ms', 'try', 'of')}, dict(code='too_old', after_ms=400, of=core.TRIES, **{'try': 2}))
        self.assertEqual(self.app.confirm(plan, lambda: self.hidden(PLAIN))['again']['code'], 'bar_hidden')   # the checks start from zero
        answer = self.app.confirm(plan, lambda: self.shot(80))
        self.assertEqual((answer['go'], answer['age_ms']), (True, 0), answer)
        for wrong in (dict(captured_ms_ago=5000), {}):   # older than its ticket by the phone, or by its time stamp
            self.auto()
            plan, old = self.app.plan(self.shot(80))['plan'], replay_client.taken(self.shot(80), self.clock.stamp())
            self.clock.forward(0.9)
            answer = self.app.confirm(plan, lambda: self.shot(80) if wrong else old, **wrong)   # noqa: B023
            self.assertEqual((answer['refused']['code'], answer.get('again')), ('capture_too_old', None), answer)
            self.assertEqual(self.app.confirm(plan, lambda: self.shot(80))['refused']['code'], 'auto_stopped')

    # ---- the better readings
    def test_an_enemy_behind_a_shield_ring(self):
        """117 of 793 recorded moves had no readable bar before the touch, most of them because a translucent ring stands in front of it for the whole wave: auto-wave never played such an enemy."""
        ring = lambda percent, board=PLAIN, **look: raw(veil(filled(percent, **look)), board)   # noqa: E731
        self.assertEqual(enemy.hp_stack(veil(filled(80))), [])   # the wave signal of the tools
        self.auto(ring(80))
        plan = self.app.plan(ring(80))
        self.assertEqual(plan['enemy_hp'], '80%')
        self.assertTrue(self.app.confirm(plan['plan'], lambda: ring(80))['go'])
        answer = self.after(plan['plan'], ring(60, other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['enemy_hp'], answer['auto']), ('same', 'same', '60%', dict(may_continue=True, reason=None)), answer)
        self.assertIn('plan', self.app.plan(frame=answer['frame_ids'][-1]))
        # work order 138: after an ended bar the wave is `unknown` (point 11), and a bar that reads empty and still stands is the last hit (point 12)
        for after, wave, code in ((ring(100, other_board()), 'unknown', 'bar_ended'), (ring(100, other_board(), art=200), 'changed', 'wave_changed'), (ring(0, other_board()), 'unknown', 'last_hit'), (ring(95, other_board()), 'unknown', 'bar_ended')):
            with self.subTest((wave, code)):
                self.auto(ring(80))
                plan = self.go(ring(80), ring(80))
                answer = self.after(plan, after)
                self.assertEqual((answer['wave'], answer['auto']['may_continue'], answer['auto']['code']), (wave, False, code), answer)
        self.app.start(mode='auto-wave')   # the arena: the tools must read the bar too, because their run state opens the next move
        self.app.read(raw(veil(filled(80, arena=True))))
        self.assertEqual(self.app.plan(raw(veil(filled(80, arena=True))))['need']['code'], 'bar_hidden')

    def test_a_new_enemy_with_three_bars_is_a_change(self):
        """gods-night/b m42: the tools see two full bars and another enemy, and the service cannot read the third bar. That takes nothing away: the wave changed, and no plan comes before the wave step.
        In auto-wave the service does not play such an enemy: nobody sees the active bar end."""
        three = lambda board=None: raw(three_bars(art=200), other_board() if board is None else board)   # noqa: E731
        self.app.start()   # preview
        answer = self.after(self.go(self.shot(100), self.shot(100)), three())
        self.assertEqual((answer['settled'], answer['wave'], answer['sub_wave'], answer.get('again')), (True, 'changed', 'unknown', None), answer)
        self.assertEqual(self.app.plan(three())['refused']['code'], 'wave_step')
        self.auto(three(PLAIN))
        self.assertEqual(self.app.plan(three(PLAIN))['need']['code'], 'bar_hidden')
        self.assertEqual(self.app.plan(*(three(PLAIN) for _ in range(3)))['refused']['code'], 'enemy_bar_unreadable')

    # ---- review 130 round 1 (High): no second reading decides
    def test_another_enemy_with_the_same_counts_gets_no_go(self):
        """The High row of review 130. The planning frame shows an enemy with a full bar; the live frame shows ANOTHER enemy with a full bar at the same place (a kill without a move of the service),
        and the two counts still show the old digits. Round 1 took the same digits as the proof of the same wave: GO, and auto-wave played on. Now the answer is the one of the rule, with any digits."""
        look = dict(count=(1, 250))
        for live in (dict(art=200, **look), dict(art=200, count=(1, 375)), dict(art=200)):   # the old digits; the digits of the next wave; no counts (the two controls of the review)
            with self.subTest(live):
                self.auto(self.shot(100, **look))
                plan = self.app.plan(self.shot(100, **look))['plan']
                answer = self.app.confirm(plan, lambda: self.shot(100, **live))   # noqa: B023
                self.assertEqual((answer['go'], answer['refused']['code'], answer['refused']['again'], answer.get('again'), answer['auto']['may_continue']), (False, 'wave_not_same', 'look', None, False), answer)
                self.assertIn('wave yes: the same bar places, every bar full and another enemy picture', answer['refused']['text'])
                self.assertEqual(self.app.confirm(plan, lambda: self.shot(100, **look))['refused']['code'], 'plan_gone')   # no second live frame opens it
                self.assertIsNone(self.session.move)   # no move is open: the result with the new enemy at 60 percent, which round 1 called `same` with `may_continue`, has nothing to judge
                self.assertEqual(self.app.result(plan, self.shot(60, other_board(), **live))['refused']['code'], 'plan_gone')
                self.assertEqual(self.app.plan(self.shot(100, **look))['refused']['code'], 'auto_stopped')
                self.assertEqual('bridge | a reading that decides nothing: `coins_yes`' in self.log(), live.get('count') == (1, 250))   # issue #113: the pair that a phone session must find has its own line
        self.auto(self.shot(100, **look))   # the control: the same enemy
        self.assertTrue(self.app.confirm(self.app.plan(self.shot(100, **look))['plan'], lambda: self.shot(100, **look))['go'])

    def test_another_enemy_on_the_next_planning_frame(self):
        """The same between a result and the next plan (the other caller of the rule without a move): the frame after the move against the next planning frame."""
        look = dict(count=(1, 250))
        for percent, wave in ((60, 'unsure'), (100, 'yes')):   # the row `not rated` of the review: another picture behind the same damaged bar (round 1: a plan); and a full bar behind another picture
            with self.subTest(percent):
                plan = self.move(80, **look)
                self.assertTrue(self.after(plan, self.shot(60, other_board(), **look))['auto']['may_continue'])
                answer = self.app.plan(self.shot(percent, other_board(), art=200, **look))
                if 'need' in answer:   # a picture that moved is looked at again, once: three more captures of the same enemy change nothing
                    self.assertEqual((percent, answer['need']['code']), (60, 'picture_moves'), answer)
                    answer = self.app.plan(*(self.shot(percent, other_board(), art=200, **look) for _ in range(3)))
                self.assertEqual((answer['refused']['code'], answer['auto']['may_continue']), ('wave_not_same', False), answer)
                self.assertIn(f'wave {wave}: ', answer['refused']['text'])
                self.assertEqual(self.app.plan(self.shot(60, other_board(), **look))['refused']['code'], 'auto_stopped')

    def test_the_scene_behind_the_counts(self):
        """Issue #90: clouds, books or rays move behind the numbers, and the rule of the tools says `the chest or coin counter stepped`. The digits are the same: no count stepped, so auto-wave goes on when the bars and the
        picture say `the same`: at the live frame, after the move and at the next plan. The next test has the digits that stop it. Digits that nobody can read stop it too."""
        still, moved = dict(count=(1, 250), sky=45), dict(count=(1, 250), sky=230)
        one, two = (filled(100, **look) for look in (still, moved))
        self.assertEqual(wave_change.judge_frames(one, two, moved=False).code, 'counter')
        self.auto(raw(one))
        self.assertTrue(self.app.confirm(self.app.plan(raw(one))['plan'], lambda: raw(two))['go'])
        plan = self.move(80, **still)
        answer = self.after(plan, self.shot(80, other_board(), **moved))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']), ('same', 'same', dict(may_continue=True, reason=None)), answer)
        plan = self.app.plan(self.shot(80, other_board(), **still))['plan']
        self.assertTrue(self.app.confirm(plan, lambda: self.shot(80, other_board(), **moved))['go'])
        # a white thing in front of the chests: nobody can say that no enemy died, and the text does not say that one did
        covered = filled(100, **moved)
        covered[104:130, 36:60] = 240
        self.auto(raw(one))
        answer = self.app.confirm(self.app.plan(raw(one))['plan'], lambda: raw(covered))
        self.assertEqual((answer['go'], answer['refused']['code'], answer['auto']['may_continue']), (False, 'wave_not_same', False), answer)
        self.assertIn('wave unsure: the chest or coin counter stepped', answer['refused']['text'])
        # Issue #113: no digits can be read (a practice stage). The text said `The coin count went up: an enemy died.`, and nobody had read that
        self.auto(raw(scene(filled(80), 45)))
        plan = self.go(raw(scene(filled(80), 45)), raw(scene(filled(80), 45)))
        answer = self.after(plan, raw(scene(filled(60), 230), other_board()))
        self.assertEqual((answer['wave'], answer['auto']['code'], answer['auto']['phone']), ('unknown', 'count_scene', phone_texts.STOPS['count_scene']), answer)
        self.assertNotIn('a reading that decides nothing', self.log())

    def test_a_real_step_of_a_count_stops(self):
        """gods-night/b p1: the next wave had the same two enemies with full bars at the same places. Only the coin count told the two waves apart. Issue #90: also when nothing else moved there (SKY 45): one digit is too
        few pixels for the rule of the tools."""
        for count, sky in itertools.product(((1, 375), (2, 250), (1, 251)), (230, 45)):
            with self.subTest(count=count, sky=sky):
                plan = self.move(80, count=(1, 250))
                answer = self.after(plan, self.shot(60, other_board(), count=count, sky=sky))
                self.assertEqual((answer['wave'], answer['auto']['may_continue'], answer['auto']['code'], answer.get('again')), ('unknown', False, 'count_stepped', None), answer)
                self.auto(self.shot(100, count=(1, 250)))
                plan = self.app.plan(self.shot(100, count=(1, 250)))['plan']
                self.assertEqual(self.app.confirm(plan, lambda: self.shot(100, count=count, sky=sky))['refused']['code'], 'wave_not_same')   # noqa: B023

    def test_a_moving_picture_with_the_same_counts_stops(self):
        """Plates that turn, a glow, a frozen enemy: the picture is another one, the bar is lower at its place and the digits of the counts are the same. Round 1 went on by the digits. Now the service
        looks again (three more captures), and stops when the picture stays another one."""
        look = dict(count=(1, 250))
        for after, note in ((dict(art=200, **look), True), (dict(art=200, count=(1, 375)), False), (dict(art=200), False)):   # the same digits; an enemy died; no count is there
            with self.subTest(after):
                plan = self.move(80, **look)
                answer = self.after(plan, self.shot(60, other_board(), **after))
                self.assertEqual({k: answer['again'][k] for k in ('code', 'try', 'of')}, dict(code='picture_moves', of=3, **{'try': 1}), answer)
                answer = self.judged(plan, self.shot(60, other_board(), **after))
                self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']['may_continue'], answer['auto']['code']), ('unknown', 'same', False, 'picture_moved'), answer)
                self.assertEqual('a reading that decides nothing: `coins`' in self.log(), note)
                self.assertEqual(self.app.plan(self.shot(60, other_board(), **look))['refused']['code'], 'wave_unsure')
        plan = self.move(80, **look)   # a bar that is full again ends a sub-wave, whatever the counts say
        answer = self.judged(plan, self.shot(100, other_board(), art=200, **look))
        self.assertEqual((answer['auto']['may_continue'], answer['sub_wave']), (False, 'ended'), answer)

    def test_a_picture_that_is_back_on_the_next_capture(self):
        """The way on for a picture that moves: the next capture is judged from zero, by the rule. With the picture of before the touch on it, the rule itself says `the same wave`."""
        look = dict(count=(1, 250))
        plan = self.move(80, **look)
        self.assertEqual(self.after(plan, self.shot(60, other_board(), art=200, **look))['again']['code'], 'picture_moves')
        self.clock.forward(0.4)
        answer = self.app.result(plan, self.shot(60, other_board(), **look))
        self.assertEqual((answer['settled'], answer['wave'], answer['sub_wave'], answer['auto']), (True, 'same', 'same', dict(may_continue=True, reason=None)), answer)
        self.assertIn('looks again (1): picture_moves', self.log())
        self.assertNotIn('a reading that decides nothing', self.log())   # the note belongs to the answer that was given


class Preview(Http):
    def test_a_plan_without_a_result_judges_its_own_frame(self):
        self.app.start()
        self.go(raw(filled(80)), raw(filled(80)))
        self.assertEqual(self.app.plan(frame(other_board(), bars='one_a100', art=200))['refused']['code'], 'wave_step')
        self.assertIn('plan', self.app.plan(frame(other_board(), bars='one_a100', art=200), wave_step=dict(step='next')))
        self.assertEqual(self.session.wave, 2)

    def test_never_the_same_move_again(self):
        self.app.start(flags={'--first-combos': '3+'})
        plan = self.go(raw(filled(80)), raw(filled(80)))
        self.after(plan, raw(filled(80)))
        self.assertEqual(self.app.plan(raw(filled(80)))['refused']['code'], 'same_move')

    def test_only_the_last_settled_frame_has_a_name(self):
        self.app.start()
        self.assertEqual(self.app.plan(frame='f1')['refused']['code'], 'frame_gone')


class WaveRules(Http):
    """Work order 154 (the options design, sections 4 and 5): the list of the choices, `session/rules`, the rules in the answers, and the rules that are to check after a sign. A rule is the word
    of the user about ONE enemy: after each sign that takes the word about the icon away, auto-wave waits until he has said the rules again; they are never dropped in silence."""
    RULE = {'--total-combos': '5+'}   # a rule about the enemy that the gallery board can meet

    def shot(self, percent=80, board=PLAIN, **look):
        return raw(filled(percent, **look), board)

    def ruled(self, flags=None, mode='auto-wave'):
        """A session in MODE whose wave has the rules FLAGS, said with `session/rules`, and then the word about the icon of the fixture."""
        self.app.start(mode=mode)
        answer = self.app.rules(self.RULE if flags is None else flags)
        self.app.post('session/wave', dict(step='same', icon_read='unknown'))
        return answer

    def word(self, **step):
        """The tap on Auto of an app that still has its word about the icon."""
        return self.app.post('session/wave', dict(dict(step='same', mode='auto-wave', icon_read='unknown'), **step))

    def check(self, answer):
        """ANSWER is the refusal of auto-wave for rules that are to check."""
        refused = answer['refused']
        self.assertEqual((refused['code'], refused['phone'], refused['again'], refused['cells']), ('rules_check', phone_texts.LATER['rules_check'], 'look', []), answer)
        self.assertEqual((answer['auto']['may_continue'], answer['auto']['code'], answer['auto']['phone']), (False, 'rules_check', phone_texts.LATER['rules_check']), answer)
        self.assertEqual(answer['rules_now'], dict(line=options.line(self.session.flags), open=True))
        self.assertNotIn('search', answer)

    def state(self):
        s = self.session
        return dict(s.flags), s.plan and s.plan['id'], s.rules_sign, s.stop, s.need_step, s.move and s.move['id'], s.wave, s.mode, id(s.last), sorted(s.kept)

    def test_the_list_and_the_feature(self):
        health = self.app.get('health')
        self.assertEqual(health, dict(service='bridge', protocol=1, features=['options', 'board', 'twos_stay', 'turned_runes', 'nobody_looks', 'long_list', 'use_count']))
        self.assertLess(len(json.dumps(health)), 1000)   # the limit of `Test connection` in the app
        found = self.app.get('options')
        self.assertEqual((found['service'], found['protocol'], found['options']), ('bridge', 1, options.listing('full')))
        self.assertEqual([entry['id'] for entry in found['options']['wave']], ['--first-combos', '--first-attr-combos', '--total-combos', '--first-wave-have', '--keep', '--clear-all', '--2-match',
                                                                                    '--shield-rule', '--l-groups', '--overlay', '--move-time-ms'])
        for path in ('/v1/options', '/v1/health'):   # the token, as every call
            self.app.http.request('GET', path)
            reply = self.app.http.getresponse()
            self.assertEqual((reply.status, json.loads(reply.read())), (401, dict(error='token')))
            self.app.http.close()
        with self.assertRaisesRegex(ValueError, '^404 '):
            self.app.get('options/wave')

    def test_an_accepted_set_is_the_whole_set_and_makes_the_open_plan_void(self):
        self.app.start()
        self.assertEqual(self.app.rules(), dict(wave=1, mode='preview', flags={}, rules=dict(line='plain', open=False), rules_now=dict(line='plain', open=False), auto=None))
        first = self.app.plan(self.shot())
        chosen = {'--2-match': 'h', '--total-combos': '5+'}
        now = dict(line='total 5+ \u00b7 2\u6d88: \u5fc3', open=False)
        self.assertEqual(self.app.rules(chosen), dict(wave=1, mode='preview', flags=chosen, rules=now, rules_now=now, auto=None))
        self.assertEqual(self.app.post('ticket', dict(plan=first['plan']))['refused']['code'], 'plan_gone')
        again = self.app.plan(frame=first['frame_ids'][0])   # the kept frames of the session stay: no second upload
        self.assertEqual({r['rule']: r['value'] for r in again['rules'] if r['source'] == 'the user, this wave'}, chosen)   # the long list of a plan keeps its name, and the solver got the rules
        self.assertEqual(again['rules_now'], now)
        self.assertGreaterEqual(again['combos'], 5)
        self.assertEqual(self.app.rules(chosen)['flags'], chosen)   # the same set again: the user looked, and the open plan is void all the same
        self.assertEqual(self.app.post('ticket', dict(plan=again['plan']))['refused']['code'], 'plan_gone')
        third = self.app.plan(frame=first['frame_ids'][0])
        before = self.state()
        self.assertEqual(self.app.rules(), dict(wave=1, mode='preview', flags=chosen, rules=now, rules_now=now, auto=None))   # without `flags`: only the question (after a lost answer)
        self.assertEqual(self.state(), before)
        self.assertTrue(self.app.confirm(third['plan'], self.shot)['go'])
        log = (self.session.folder / 'actions.log').read_text(encoding='utf-8')
        self.assertEqual(len(re.findall(r'bridge \| rules \| wave=1 mode=preview flags=\{"--2-match": "h", "--total-combos": "5\+"\}', log)), 2)
        self.assertEqual(log.count('bridge | rules | '), 2)   # the question without `flags` writes no such line
        self.assertEqual(re.findall(r'\| the plan (t\d+) is void', log), ['t001', 't002'])
        self.app.start()
        self.app.rules(chosen)
        self.assertEqual((self.app.rules({})['rules'], self.session.flags), (dict(line='plain', open=False), {}))   # an empty object is the plain wave
        self.assertEqual([json.loads(row)['call'] for row in (self.session.folder / 'bridge.jsonl').read_text(encoding='utf-8').splitlines()], ['session/start', 'session/rules', 'session/rules'])

    def test_an_accepted_set_takes_the_word_about_the_icon_away_and_stops_auto_wave(self):
        self.auto()
        plan = self.app.plan(self.shot())
        self.assertTrue(plan['auto']['may_continue'])
        answer = self.app.rules(self.RULE)
        self.assertEqual((answer['auto']['may_continue'], answer['auto']['code'], answer['auto']['phone']), (False, 'rules_changed', phone_texts.STOPS['rules_changed']), answer)
        self.assertIsNone(self.session.icon)   # the word was `no rule beside THESE rules`
        self.assertEqual(self.app.post('ticket', dict(plan=plan['plan']))['refused']['code'], 'plan_gone')
        self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'auto_stopped')   # only a wave step starts auto-wave again
        self.app.post('session/wave', dict(step='same'))
        refused = self.app.plan(self.shot())['refused']
        self.assertEqual((refused['code'], refused['icon']['code']), ('enemy_rule', 'icon_unnamed'), refused)   # the next auto plan asks about the icon again
        plan = self.app.plan(self.shot(), wave_step=dict(step='same', icon_read='unknown'))   # and that question is no sign: the answer to it opens the wave
        self.assertEqual((plan['auto']['may_continue'], plan['rules_now']), (True, dict(line='total 5+', open=False)), plan)
        self.assertEqual(self.app.plan(*(frame(bars=None) for _ in range(3)))['refused']['code'], 'enemy_bar_unreadable')
        answer = self.app.rules(self.RULE)   # a stop that is there stays
        self.assertEqual((answer['auto']['may_continue'], answer['auto']['code']), (False, 'enemy_bar_unreadable'), answer)

    def test_a_refused_set_changes_nothing(self):
        self.ruled(mode='preview')
        plan = self.app.plan(self.shot())
        before = self.state()
        self.assertEqual((before[:3], self.session.icon), ((self.RULE, plan['plan'], None), 'unknown'))
        now = dict(line='total 5+', open=False)
        general = phone_texts.LATER['rules_refused']
        titled = lambda name: f'The PC does not take this rule: {options.title(name)}. The rules did not change.'   # noqa: E731
        for name, flags, option, phone in (
                ('an option of ONE_BOARD', {'--start': '0,0'}, '--start', general), ('an option of MECHANIC', {'--squares': '3,w'}, '--squares', general), ('an option of NOT_HERE', {'--sticky': ''}, '--sticky', general),
                ('a search internal', {'--beam': '800'}, '--beam', general), ('a value outside the choices', {'--first-combos': '3+'}, '--first-combos', titled('--first-combos')),
                ('an option that had a row before work order 168', {'--max-moves': '32'}, '--max-moves', general), ('2\u6d88 beside L shapes', {'--2-match': 'h', '--l-groups': '1'}, '--l-groups', 'L shapes go alone: clear the other rules first.'),
                ('a good rule and a bad one', {'--2-match': 'h', '--shield-rule': 'keep:1'}, '--shield-rule', titled('--shield-rule')),
                ('two choices that the solver refuses together, and the list cannot say it', {'--first-combos': 'max', '--total-combos': '6+'}, '--first-combos', "'Try most' goes without a rule for 'Combos, whole move'."),
                ('L shapes beside another rule', {'--l-groups': '3', '--clear-all': 'd'}, '--l-groups', 'L shapes go alone: clear the other rules first.'),
                ('a set in another order', {'--clear-all': 'f,w'}, '--clear-all', titled('--clear-all')), ('a rule that had a row before work order 170', {'--first-wave-no': 'f'}, '--first-wave-no', general), ('a pair of not_together', {'--first-wave-have': 'w,f', '--keep': 'f'}, '--first-wave-have', "One colour cannot be 'must clear' and 'never' in the first batch.")):
            with self.subTest(name):
                answer = self.app.rules(flags)
                refused = answer['refused']
                self.assertEqual({k: refused[k] for k in ('code', 'option', 'phone', 'again', 'cells')}, dict(code='rules_refused', option=option, phone=phone, again='look', cells=[]), refused)
                self.assertLessEqual(len(refused['phone']), 90)
                self.assertTrue(refused['text'].endswith('Nothing changed') or refused['text'].endswith('In the app: ' + phone), refused['text'])
                self.assertEqual((answer['rules'], answer['rules_now'], answer['auto']), (now, now, None), answer)
                self.assertEqual(self.state(), before)
                self.assertIsNone(self.session.icon)   # the one thing that a refusal takes: the word about the icon, as every refusal that the list of the app does not keep
        version = self.app.get('options')['options']['version']
        for name, body in (('an old version of the list', dict(options='0' * 12, flags={})), ('no version', dict(flags={})), ('the version of a list with another team', dict(options=options.listing('full', [])['version'], flags={}))):
            with self.subTest(name):
                answer = self.app.post('session/rules', body)
                self.assertEqual((answer['refused']['code'], answer['refused']['phone'], answer['rules']), ('options_changed', phone_texts.LATER['options_changed'], now), answer)
                self.assertEqual(self.state(), before)
        self.assertNotEqual(version, '0' * 12)
        self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])   # the plan of before the refusals is still the open plan
        self.ruled()   # auto-wave: a refusal stops it, as every refusal does; it changes no rule and is no sign for the rules
        answer = self.app.rules({'--beam': '800'})
        self.assertEqual((answer['refused']['code'], answer['auto']['may_continue'], answer['auto']['code'], self.session.flags, self.session.icon, self.session.rules_sign), ('rules_refused', False, 'rules_refused', self.RULE, None, None), answer)

    def test_a_request_that_is_not_valid(self):
        self.app.start()
        version = self.app.get('options')['options']['version']
        for body in (dict(options=version, flags=[]), dict(options=version, flags='--first-combos=5+'), dict(options=version, flags={'--first-combos': 5}), dict(options=version, flags={'--first-combos': '5' * 81}),
                     dict(options=5, flags={}), dict(options='0' * 65), dict(options=version, flags={}, mode='auto-wave'), dict(options=version, flags={}, step='same')):
            with self.subTest(body=body):
                with self.assertRaisesRegex(ValueError, '^400 '):
                    self.app.post('session/rules', body)
                self.assertEqual(self.session.flags, {})
        with self.assertRaisesRegex(ValueError, '^400 .*no such session'):
            self.app.send('session/rules', dict(session='0' * 16, options=version, flags={}))

    def test_a_use_that_comes_late(self):
        """Issue #138, L3: the app gave up on a Use, the user tapped Use again, and then the first request arrives on its old connection. With `wave` and `use` it is refused and nothing changes."""
        def use(number, wave=1, flags=None):
            return self.app.post('session/rules', dict(options=version, flags=self.RULE if flags is None else flags, wave=wave, use=number))

        def late(answer, flags, before):
            self.assertEqual({k: answer['refused'][k] for k in ('code', 'phone', 'again', 'cells')}, dict(code='rules_refused', phone=phone_texts.LATE_USE, again='look', cells=[]), answer)
            self.assertNotIn('option', answer['refused'])   # no rule of the set is wrong
            self.assertEqual((answer['rules'], self.state()), (dict(line=options.line(flags), open=False), before), answer)

        self.assertLessEqual(len(phone_texts.LATE_USE), 90)
        self.app.start()
        version, newer = self.app.get('options')['options']['version'], {'--2-match': 'h'}
        self.assertEqual(use(2, flags=newer)['flags'], newer)
        plan = self.app.plan(self.shot())
        before = self.state()
        for number in (1, 2):   # the one of before, and the same number once more
            late(use(number), newer, before)
        late(use(3, wave=2), newer, before)   # a wave that the session does not have
        self.assertIn('ticket', self.app.post('ticket', dict(plan=plan['plan'])))   # the open plan stays
        self.assertEqual(use(4)['flags'], self.RULE)
        self.assertEqual(use(6, flags={'--beam': '800'})['refused']['option'], '--beam')   # a set that the PC does not take was the newest word all the same
        late(use(5, flags=newer), self.RULE, self.state())
        self.assertEqual(self.app.post('session/rules', dict(wave=9, use=1))['flags'], self.RULE)   # the question is never refused
        self.assertEqual(self.app.rules(newer)['flags'], newer)   # an app that does not send the two: as before
        self.app.post('session/wave', dict(step='next'))
        late(use(7), {}, self.state())   # the rules of wave 1 do not come to wave 2
        self.assertEqual(use(8, wave=2)['flags'], self.RULE)
        for wrong in (dict(use=9), dict(wave=2), dict(wave=2, use='9'), dict(wave=2, use=9.0), dict(wave=True, use=9), dict(wave=2, use=0), dict(wave=0, use=9)):
            with self.subTest(wrong), self.assertRaisesRegex(ValueError, '^400 .*wave and use'):
                self.app.post('session/rules', dict(options=version, flags=newer, **wrong))
            self.assertEqual((self.session.flags, self.session.use), (self.RULE, 8))

    def test_a_use_that_comes_late_in_auto_wave(self):
        self.ruled()
        self.app.post('session/rules', dict(options=self.app.get('options')['options']['version'], flags=self.RULE, wave=1, use=2))
        self.word()
        answer = self.app.post('session/rules', dict(options=self.app.get('options')['options']['version'], flags={}, wave=1, use=1))
        self.assertEqual((answer['auto']['may_continue'], answer['auto']['code'], answer['auto']['phone'], answer['rules']), (False, 'rules_refused', phone_texts.LATE_USE, dict(line='total 5+', open=False)), answer)
        self.assertIsNone(self.session.rules_sign)   # it says nothing about the enemy
        self.word()
        self.assertIn('combos', self.app.plan(self.shot()))   # one tap on Auto, and the wave goes on with the rules of the newest Use
        self.assertEqual(self.session.flags, self.RULE)

    def test_with_an_open_move_and_after_a_wave_change(self):
        self.app.start()
        self.app.rules(self.RULE)
        plan = self.go(self.shot(), self.shot())
        answer = self.app.rules({})
        self.assertEqual((answer['refused']['code'], answer['refused']['phone'], answer['rules']['line']), ('result_missing', core.PHONE['result_missing'], 'total 5+'), answer)
        self.assertEqual((self.session.flags, self.session.move['id']), (self.RULE, plan))
        old = lambda: self.app.post('session/rules', dict(options='0' * 12, flags={}))['refused']['code']   # noqa: E731
        self.assertEqual(old(), 'options_changed')   # an old list comes first, whatever else is open (issue #138, L1): the app must ask for the new one in each case
        judged = self.judged(plan, frame(other_board(), bars='one_a100', art=200))   # the move is still open, and its result is judged as always
        self.assertEqual(old(), 'options_changed')
        self.assertEqual((judged['wave'], judged['rules'], judged['rules_now']), ('changed', dict(line='total 5+', open=True), dict(line='total 5+', open=True)), judged)
        for _ in range(2):
            answer = self.app.rules({})
            self.assertEqual((answer['refused']['code'], answer['refused']['phone'], answer['rules']), ('wave_step', core.PHONE['wave_step'], dict(line='total 5+', open=True)), answer)
            self.assertEqual((self.session.flags, self.session.need_step.code), (self.RULE, 'wave_step'))
            self.assertEqual(self.app.plan(frame(other_board(), bars='one_a100', art=200))['refused']['code'], 'wave_step')   # the step is still necessary
        stepped = self.app.post('session/wave', dict(step='next'))
        self.assertEqual((stepped['wave'], stepped['flags'], stepped['rules']), (2, {}, dict(line='plain', open=False)), stepped)   # each wave starts plain
        self.assertEqual(self.app.rules(self.RULE)['rules'], dict(line='total 5+', open=False))

    def test_after_an_ended_bar_the_step_comes_first_and_the_rules_stay_open_over_it(self):
        self.app.start()
        self.app.rules(self.RULE)
        plan = self.go(self.shot(), self.shot())
        judged = self.judged(plan, self.shot(99, other_board()))
        self.assertEqual((judged['sub_wave'], judged['rules']), ('ended', dict(line='total 5+', open=True)), judged)
        answer = self.app.rules(self.RULE)
        self.assertEqual((answer['refused']['code'], answer['refused']['phone']), ('wave_step', phone_texts.LATER['hp_bar_ended']), answer)   # the one code of the design, the words of this state
        self.assertEqual(self.app.plan(self.shot(99, other_board()))['refused']['code'], 'hp_bar_ended')
        stepped = self.app.post('session/wave', dict(step='same'))   # `it is still this wave` is no look at the rules
        self.assertEqual(stepped['rules'], dict(line='total 5+', open=True))
        warned = self.app.plan(self.shot(99, other_board()))
        self.assertEqual((warned['warnings'][0], warned['rules_now']), ('rules to check (total 5+): the enemy may have changed', dict(line='total 5+', open=True)), warned)
        self.assertTrue(self.app.confirm(warned['plan'], lambda: self.shot(99, other_board()))['go'])   # preview: the user sees the path and the warning, and taps Go himself
        plan = warned['plan']
        judged = self.judged(plan, self.shot(70, PLAIN))
        self.assertEqual((judged['wave'], judged['sub_wave'], judged['rules']['open']), ('same', 'same', True), judged)
        last, kept = self.session.last, {name: id(shots) for name, shots in self.session.kept.items()}
        self.assertTrue(last is not None and len(kept) == 1)
        self.assertEqual(self.app.rules(self.RULE)['rules'], dict(line='total 5+', open=False))
        self.assertIs(self.session.last, last)   # an accepted set is not the word `it is still this wave`: the last judged frame and the kept frames stay
        self.assertEqual({name: id(shots) for name, shots in self.session.kept.items()}, kept)
        self.assertEqual(self.app.plan(frame=judged['frame_ids'][-1])['warnings'][:1], ['the enemy icon reads `unknown` and the flags of this wave do not cover it: read the enemy text and set the flags'])

    def test_after_a_frame_that_shows_nothing_sure_the_step_comes_first_too(self):
        """Review 138, M1 (`wave_unsure`): `session/rules` has ONE code for each state that needs a wave step, with the words of the state; the plan keeps its own code."""
        self.app.start()
        self.app.rules(self.RULE)
        plan = self.go(self.shot(), self.shot())
        judged = self.judged(plan, frame(other_board(), bars=None))
        self.assertEqual((judged['wave'], self.session.need_step.code, judged['rules']), ('unknown', 'wave_unsure', dict(line='total 5+', open=True)), judged)
        for _ in range(2):
            answer = self.app.rules({})
            self.assertEqual((answer['refused']['code'], answer['refused']['phone'], self.session.flags), ('wave_step', phone_texts.LATER['wave_unsure'], self.RULE), answer)
            self.assertEqual(self.app.plan(self.shot(60, other_board()))['refused']['code'], 'wave_unsure')
        self.app.post('session/wave', dict(step='same'))
        self.assertEqual(self.app.rules({})['rules'], dict(line='plain', open=False))

    def test_the_sentence_about_the_rules_is_the_first_warning_and_the_full_bar_is_the_last(self):
        """The merge of work order 138 round 3: rules that are to check AND an HP bar that was full before and after the move. The app of work order 153 drops `warnings[0]` exactly when
        `rules_now.open` is true: the sentence about the rules is the first line, the new line of order 138 is the last one, and the question about the icon stands between them."""
        check = 'rules to check (total 5+): the enemy may have changed'
        self.app.start()
        self.app.rules(self.RULE)
        plan = self.go(self.shot(100), self.shot(100))
        judged = self.judged(plan, self.shot(100, other_board()))
        self.assertEqual((judged['wave'], judged['sub_wave'], judged['rules_now']), ('same', 'unknown', dict(line='total 5+', open=True)), judged)
        first = self.app.plan(self.shot(100, other_board()))
        self.assertEqual((first['warnings'][0], first['warnings'][-1], len(first['warnings']), first['rules_now']['open']), (check, phone_texts.STILL_FULL, 3, True), first)
        self.assertIn('the enemy icon reads `unknown`', first['warnings'][1])
        second = self.app.plan(self.shot(100, other_board()))   # the line of the full bar comes one time; the sentence about the rules stays the first one while they are open
        self.assertEqual((second['warnings'][0], len(second['warnings']), phone_texts.STILL_FULL in second['warnings']), (check, 2, False), second)
        self.app.rules(self.RULE)   # the user looked: no sentence about the rules, and so no `warnings[0]` that a client drops
        third = self.app.plan(self.shot(100, other_board()))
        self.assertEqual((len(third['warnings']), third['rules_now']['open']), (1, False), third)
        self.assertIn('the enemy icon reads `unknown`', third['warnings'][0])

    def test_each_sign_opens_the_rules_and_auto_wave_waits(self):
        """The signs of work order 138, point 5 (the ONE function `_doubt`): an HP-bar answer that is not `same`, a wave that is not `same`, `wave_not_same`, a bar that cannot be read, each stop
        after a move. After each: `rules_check` at the next plan of auto-wave, and the same rules again open it."""
        def after_a_move(before, after, expect):
            plan = self.go(self.shot(before), self.shot(before))
            answer = self.judged(plan, after)
            self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']['may_continue'], answer['rules']), (*expect, False, dict(line='total 5+', open=True)), answer)
        cases = {
            'the HP bar ended': lambda: after_a_move(80, self.shot(99, other_board()), ('unknown', 'ended')),
            'the HP bar is full before and after': lambda: after_a_move(100, self.shot(100, other_board()), ('same', 'unknown')),
            'the wave changed': lambda: after_a_move(80, frame(other_board(), bars='one_a100', art=200), ('changed', 'ended')),
            'a bar that cannot be read after the move': lambda: after_a_move(80, frame(other_board(), bars=None), ('unknown', 'unknown')),
            'the board did not change': lambda: after_a_move(80, self.shot(60), ('same', 'same')),
            'wave_not_same at the confirm': lambda: self.assertEqual(self.app.confirm(self.app.plan(self.shot(60))['plan'], lambda: self.shot(75))['refused']['code'], 'wave_not_same'),
            'a bar that cannot be read at the plan': lambda: self.assertEqual(self.app.plan(*(frame(bars=None) for _ in range(3)))['refused']['code'], 'enemy_bar_unreadable'),
        }
        for name, sign in cases.items():
            with self.subTest(name):
                picture = lambda: self.shot(60, other_board())   # noqa: E731
                self.assertEqual(self.ruled()['rules'], dict(line='total 5+', open=False))
                sign()
                self.assertEqual((self.session.flags, self.session.rules_sign is not None), (self.RULE, True))   # never dropped: to check
                self.assertEqual(self.word()['rules'], dict(line='total 5+', open=True))
                self.check(self.app.plan(picture()))
                self.assertEqual(self.app.rules(self.RULE)['rules'], dict(line='total 5+', open=False))   # the user looked: the same set
                self.word()
                plan = self.app.plan(picture())
                self.assertEqual((plan.get('auto'), plan.get('rules_now')), (dict(may_continue=True, reason=None), dict(line='total 5+', open=False)), plan)

    def test_the_signs_that_are_no_answer_about_the_enemy(self):
        """Issue #138, L1: four more places that call `_doubt` as a sign, and no test held one of them. L2: a live frame that did not surely show the enemy, and no other one came."""
        def fault():
            with patch.object(self.bridge.seam, 'plan', side_effect=RuntimeError('made up')), contextlib.redirect_stderr(None), self.assertRaisesRegex(ValueError, '^500 '):
                self.app.plan(self.shot())

        def text_beside_the_next_plan():
            plan = self.go(self.shot(), self.shot())
            type(self).screen = dict(hp=(300, 1000))
            self.assertEqual(self.after(plan, self.shot(60, other_board()))['rules_now']['open'], False)   # the pictures say `the same wave`
            self.assertEqual(self.app.plan(self.shot(60, other_board()))['refused']['code'], 'auto_stopped')
            type(self).screen = {}

        def no_other_live_frame():
            refused = self.app.confirm(self.app.plan(self.shot())['plan'], lambda: frame(bars=None))
            self.assertEqual((refused['again']['code'], refused['rules_now']['open']), ('bar_hidden', False), refused)   # while the service waits it is no sign: the next live frame can show the enemy

        for name, sign in (('a fault inside a plan', fault), ('a result for a move that is not open', lambda: self.app.result('0' * 16, self.shot())), ('the text of the screen after the last move', text_beside_the_next_plan),
                           ('no other live frame came', no_other_live_frame)):
            with self.subTest(name):
                self.ruled()
                sign()
                self.assertEqual(self.word()['rules'], dict(line='total 5+', open=True))
                self.check(self.app.plan(self.shot(60, other_board())))
        self.ruled()   # a plan in the place of that live frame, and then the step
        no_other_live_frame()
        self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'auto_stopped')
        self.assertEqual(self.word()['rules'], dict(line='total 5+', open=True))
        self.ruled()   # the live frame that came too late says nothing about the enemy
        plan = self.app.plan(self.shot())['plan']
        self.assertEqual(self.app.confirm(plan, lambda: (self.clock.forward(3.01), self.shot())[1])['again']['code'], 'too_old')
        self.assertEqual(self.word()['rules'], dict(line='total 5+', open=False))
        self.ruled(mode='preview')   # preview: a move without a result, and the next planning frame is the one after it
        self.go(self.shot(), self.shot())
        plan = self.app.plan(self.shot(60, other_board()))
        self.assertEqual((plan['warnings'][0], plan['rules_now']), ('rules to check (total 5+): the enemy may have changed', dict(line='total 5+', open=True)), plan)

    def test_only_the_rules_again_or_a_step_with_flags_close_them(self):
        picture = lambda: self.shot(60, other_board())   # noqa: E731
        self.ruled()
        plan = self.go(self.shot(), self.shot())
        self.judged(plan, self.shot(99, other_board()))
        for _ in range(2):   # the tap on Auto, again and again
            self.word()
            self.check(self.app.plan(picture()))
        self.assertEqual(self.app.rules()['rules'], dict(line='total 5+', open=True))   # the question alone is no look
        self.assertEqual(self.app.rules({'--total-combos': '11+'})['refused']['code'], 'rules_refused')   # a refused set is none either
        self.word()
        self.check(self.app.plan(picture()))
        preview = self.app.plan(picture(), wave_step=dict(step='same', mode='preview', icon_read='unknown'))   # preview warns in the first line and plans
        self.assertEqual((preview['warnings'], preview['rules_now']), (['rules to check (total 5+): the enemy may have changed'], dict(line='total 5+', open=True)), preview)
        self.word()
        self.check(self.app.plan(picture()))
        stepped = self.word(flags=self.RULE)   # a wave step that names the flags says the rules (`Use rule` of the app of work order 132)
        self.assertEqual(stepped['rules'], dict(line='total 5+', open=False))
        self.assertTrue(self.app.plan(picture())['auto']['may_continue'])

    def test_a_plain_wave_and_a_wave_with_only_path_rules_are_never_open(self):
        for flags, line in (({}, 'plain'), ({'--move-time-ms': '3000'}, 'time 3 s'), ({'--move-time-ms': '4000'}, 'time 4 s')):
            with self.subTest(line):
                self.ruled(flags)
                plan = self.go(self.shot(), self.shot())
                judged = self.judged(plan, self.shot(99, other_board()))
                self.assertEqual((judged['sub_wave'], judged['auto']['may_continue'], judged['rules']), ('ended', False, dict(line=line, open=False)), judged)
                self.word()
                plan = self.app.plan(self.shot(60, other_board()))
                self.assertEqual((plan.get('auto'), plan.get('rules_now')), (dict(may_continue=True, reason=None), dict(line=line, open=False)), plan)
        self.app.start(mode='auto-wave', flags={'--stop-rows': '0'})   # a flag of another call that the list does not offer counts as a rule about the enemy
        self.word()
        self.assertEqual(self.app.plan(*(frame(bars=None) for _ in range(3)))['refused']['code'], 'enemy_bar_unreadable')
        self.assertEqual(self.word()['rules'], dict(line='other: 1', open=True))
        self.check(self.app.plan(self.shot()))

    def test_the_non_heart_combos_and_the_move_time_of_the_panel(self):
        """Work order 158: `session/rules` brings the two most typed options that the list did not have. The solver gets the combos as they are, and the move time as a path of 32 cells at most;
        the service judges the time of the move itself against the 1.5 s too (less 150 ms)."""
        chosen = {'--first-attr-combos': '4+', '--move-time-ms': '1500'}
        for took, code in ((1350, None), (1351, 'time_wrong')):
            with self.subTest(took=took):
                self.assertEqual(self.ruled(chosen)['rules'], dict(line='first 4+ non-Heart \u00b7 time 1.5 s', open=False))
                plan = self.app.plan(self.shot())
                got = {r['rule']: (r['value'], r['source']) for r in plan['rules']}
                self.assertEqual((got['--first-attr-combos'], got['--max-moves']), (('4+', 'the user, this wave'), ('32', 'move time and touch profile')), plan)
                self.assertNotIn('--move-time-ms', got)
                self.assertEqual((plan['results']['FIRST_ATTR_COMBOS_RESULT'].endswith(' ok'), plan['moves'] <= 32, plan['touch']['ms'] <= 1350), (True, True, True), plan)
                self.assertTrue(self.app.confirm(plan['plan'], lambda: self.shot(70))['go'])
                self.app.touch_ms = took
                judged = self.judged(plan['plan'], self.shot(60, other_board()))
                self.assertEqual((judged['wave'], judged['sub_wave'], judged['auto']['may_continue'], judged['auto'].get('code')), ('same', 'same', code is None, code), judged)

    def test_l_shapes_of_the_panel(self):
        """Work order 158, for the owner's enemy of 2026-12-26 (at least 3 L shapes in the first batch): the plan has them (counted again by the check of turn.py on the route that the app would play),
        and the search `fast` plans at its first try (work order 163: the L search takes `--search-ms`). Work order 174: the kind has its live proof (first_live.PROVEN), so preview says nothing about
        a first live use and auto-wave plays it. After a sign that the enemy can be another one the rule is to check as before."""
        import mechanics
        self.enterContext(patch.dict(self.service.bridge.speeds, full=(('--search-states=600000',), None), fast=(('--search-ms=2000',), ('--search-states=600000',))))
        for speed, flags in (('full', {'--l-groups': '2'}), ('fast', {'--l-groups': '1', '--move-time-ms': '4500'})):
            with self.subTest(speed):
                self.app.start(speed=speed)
                self.assertEqual(self.app.rules(flags)['flags'], flags)
                plan = self.app.plan(self.shot())
                self.assertEqual((plan.get('first_live_kind'), plan['results'].get('L_GROUPS_RESULT', '')[-3:], plan['search']['ran']), (None, ' ok', speed), plan)
                self.assertFalse([w for w in plan['warnings'] if 'first live use' in w], plan['warnings'])
                runes, route = ['wfgldh'.index(c) for row in plan['board'] for c in row], [int(p[0]) + 6 * int(p[2]) for p in plan['path']]
                for a, b in zip(route, route[1:]):
                    runes[a], runes[b] = runes[b], runes[a]
                self.assertGreaterEqual(len(mechanics.l_groups(runes)), int(flags['--l-groups']), plan)
                self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])   # preview: the user looked at the path and tapped Go
        self.ruled({'--l-groups': '1'})
        plan = self.app.plan(self.shot())
        self.assertEqual((plan.get('first_live_kind'), plan['auto'], plan['results']['L_GROUPS_RESULT'][-3:]), (None, dict(may_continue=True, reason=None), ' ok'), plan)
        self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])
        judged = self.judged(plan['plan'], frame(other_board(), bars='one_a100', art=200))   # another enemy: the wave step first, then the rule
        self.assertEqual((judged['wave'], judged['auto']['may_continue'], judged['rules_now']), ('changed', False, dict(line='L x1', open=True)), judged)
        self.word()
        self.check(self.app.plan(self.shot(60, other_board())))

    def test_runes_that_clear_in_twos(self):
        """Work order 168 (2\u6d88, the owner's battle of 2026-12-26): `session/rules` brings the colours, the solver gets them, and the first batch and the whole move of the plan are the count of
        plan_replay.py on the route that the app would play. Preview says that it is a first live use, auto-wave holds. It is a word about the team: no sign puts it in doubt."""
        import plan_replay
        cells = lambda some: {tuple(map(int, c.split(','))) for c in some}   # noqa: E731
        for flags, two, when in (({'--2-match': 'h'}, 'h', 'all'), ({'--2-match': 'w,h', '--total-combos': '7+'}, 'wh', 'all'), ({'--2-match': 'w,h,first'}, 'wh', 'first'), ({'--2-match': 'w,h,later'}, 'wh', 'later')):
            with self.subTest(two, when=when):
                self.app.start()
                self.assertEqual(self.app.rules(flags)['flags'], flags)
                plan = self.app.plan(self.shot())
                self.assertEqual((plan.get('first_live_kind'), {r['rule']: r['value'] for r in plan['rules'] if r['source'] == 'the user, this wave'}), ({'all': 'two_match'}.get(when, f'two_match_{when}'), rules.typed(flags)), plan)
                self.assertEqual([r['value'] for r in plan['rules'] if r['rule'] == '--2-match-when'], [] if when == 'all' else [when])   # what the solver got
                self.assertIn(f'first live use ({plan["first_live_kind"]})', plan['warnings'][0])
                board = plan_replay.moved({(x, y): c for y, row in enumerate(plan['board']) for x, c in enumerate(row)}, [tuple(map(int, c.split(','))) for c in plan['path']])
                found = plan_replay.batches(board, two, when=when)
                self.assertEqual((found[0].combos, found[0].cells, sum(b.combos for b in found)), (plan['first_batch']['combos'], cells(plan['first_batch']['cells']), plan['combos']), plan)
                self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])   # preview: the user looked at the path and tapped Go
        self.app.start()
        for value in ('h,first,later', 'first'):   # the panel lets the user mark the two keys together, or one alone
            refused = self.app.rules({'--2-match': value})['refused']
            self.assertEqual((refused['code'], refused['option'], refused['phone'][:5]), ('rules_refused', '--2-match', 'Take ' if 'h' in value.split(',') else 'Mark '), refused)
        self.app.start(flags={'--2-match': 'h', '--2-match-when': 'first'})   # the way of spin.sh
        said = self.app.rules()
        self.assertEqual((said['flags'], said['rules']['line']), ({'--2-match': 'h,first'}, '2\u6d88 1st: \u5fc3'))   # one form: the panel marks its keys from it
        self.app.rules({'--2-match': 'h'})
        with patch.object(seam.spin_one.plan_replay, 'check', return_value='all batches: 6 combos by the second count, 7 in the plan'):
            refused = self.app.plan(self.shot())['refused']
        self.assertEqual((refused['code'], refused['phone']), ('two_match_count', phone_texts.TOOLS['two_match_count']), refused)
        self.ruled({'--2-match': 'h'})
        self.assertEqual(self.app.plan(*(frame(bars=None) for _ in range(3)))['refused']['code'], 'enemy_bar_unreadable')   # a sign that the enemy may be another one
        self.assertEqual(self.word()['rules'], dict(line='2\u6d88: \u5fc3', open=False))
        plan = self.app.plan(self.shot())
        self.assertEqual((plan['first_live_kind'], plan['auto']['may_continue'], plan['auto']['code']), ('two_match', False, 'first_live_kind'), plan)
        self.assertEqual(self.app.confirm(plan['plan'], self.shot)['refused']['code'], 'auto_stopped')
        self.assertEqual(self.app.post('session/wave', dict(step='next', mode='preview'))['flags'], {})   # at Next wave it goes, as every rule does

    def test_runes_that_stay_on_the_board(self):
        """Work order 170 (issue #157, the row `Never clear`): `session/rules` brings the colours, the solver gets them as the options of spin.sh, and no batch of the route that the app would play clears one of them, by the
        count of plan_replay.py on the board and the route of the answer. No new hold: auto-wave plays such a plan. All six colours: no path, at once, with the reason."""
        import plan_replay
        for flags, keep, solver, line in (({'--keep': 'l'}, 'l', {'--keep': 'l'}, 'keep: \u5149'), ({'--keep': 'f,g'}, 'fg', {'--keep': 'f,g'}, 'keep: \u706b\u6728'), ({'--keep': 'l,first'}, 'l', {'--first-wave-no': 'l'}, 'never 1st: \u5149'),
                                          ({'--keep': 'h', '--2-match': 'w,h', '--total-combos': '4+'}, 'h', {'--keep': 'h', '--2-match': 'w,h', '--total-combos': '4+'}, 'total 4+ \u00b7 keep: \u5fc3 \u00b7 2\u6d88: \u6c34\u5fc3')):
            with self.subTest(flags):
                self.app.start()
                if '--total-combos' in flags:   # (a value that the panel does not offer: the wave step of a call of before)
                    self.app.post('session/wave', dict(step='same', flags=flags))
                else:
                    self.assertEqual(self.app.rules(flags)['flags'], flags)   # as it was sent: the app compares the two
                plan = self.app.plan(self.shot())
                self.assertEqual((plan['rules_now']['line'], {r['rule']: r['value'] for r in plan['rules'] if r['source'] == 'the user, this wave'}), (line, solver), plan)
                board = plan_replay.moved({(x, y): c for y, row in enumerate(plan['board']) for x, c in enumerate(row)}, [tuple(map(int, c.split(','))) for c in plan['path']])
                found = plan_replay.batches(board, 'wh' if '--2-match' in flags else '')
                self.assertEqual(sum(b.combos for b in found), plan['combos'], plan)
                self.assertFalse(set(keep) & set(''.join(b.colours for b in (found[:1] if 'first' in flags['--keep'] else found))), plan)
                self.assertEqual((plan.get('first_live_kind'), plan['results'].get('KEEP_RESULT')), ('two_match' if '--2-match' in flags else None, None if 'first' in flags['--keep'] else f'kept {",".join(keep)} ok'), plan)
                if 'first' in flags['--keep']:
                    self.assertNotIn('kept', plan)
                else:   # 天降: the share of the played falls in which they stay, as a field and as a line (never the word `safe`)
                    self.assertEqual((plan['kept']['types'], plan['kept']['falls'], 0 <= plan['kept']['stays'] <= 100), (keep, 400, True), plan)
                    self.assertEqual(plan['warnings'][0], f'{options.signs(keep)} stay{"s" if len(keep) == 1 else ""} {plan["kept"]["stays"]}%')   # in front of each other line (work order 179)
                    self.assertNotIn('safe', ' '.join(plan['warnings']).lower())
                self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])
        for six in ('w,f,g,l,d,h', 'w,f,g,l,d,h,first'):   # nothing blocks the six marks, and the answer comes without a search
            self.app.start()
            self.assertEqual(self.app.rules({'--keep': six})['flags'], {'--keep': six})
            answer = self.app.plan(self.shot())
            self.assertEqual((answer['refused']['code'], answer['refused']['phone']), ('no_plan', 'No path: all six types are marked, so no rune can clear. Tap Rules.'), answer)
            self.assertNotIn('LADDER', ''.join(p.read_text(encoding='utf-8') for p in self.session.folder.glob('t*.log')))
        self.app.start()
        self.app.rules({'--keep': 'l'})
        with patch.object(seam.spin_one.plan_replay, 'keeps', return_value='batch 2 clears runes that must stay: Light'):   # the second count, before any touch
            refused = self.app.plan(self.shot())['refused']
        self.assertEqual((refused['code'], refused['phone']), ('keep_count', phone_texts.TOOLS['keep_count']), refused)
        self.ruled({'--keep': 'l'})
        plan = self.app.plan(self.shot())
        self.assertEqual((plan.get('first_live_kind'), plan['auto']['may_continue']), (None, True), plan)
        self.assertEqual(self.app.post('session/wave', dict(step='next', mode='preview'))['flags'], {})   # at Next wave it goes, as every rule does

    def test_many_runes_of_a_colour(self):
        """Work order 170 (issue #158, `most` of the row `Clear a colour`): a wish. The solver gets `--prefer`, the answer says how many runes of the colours the route clears (the count of plan_replay.py on the board
        and the route), and the line for the status stands in front of the other warnings. No hold, no doubt, no refusal: without `most` the same colours can end with `No path`."""
        import plan_replay
        for flags, types, line in (({'--clear-all': 'w,d,most'}, 'wd', 'most: \u6c34\u6697'), ({'--clear-all': 'w,f,g,l,d,h,most'}, 'wfgldh', 'most: all 6'), ({'--clear-all': 'f,most', '--keep': 'l'}, 'f', 'keep: \u5149 \u00b7 most: \u706b')):
            with self.subTest(flags):
                self.app.start()
                self.assertEqual(self.app.rules(flags)['flags'], flags)   # as it was sent: the app compares the two
                plan = self.app.plan(self.shot())
                self.assertEqual((plan['rules_now']['line'], {r['rule']: r['value'] for r in plan['rules'] if r['source'] == 'the user, this wave'}), (line, rules.typed(flags)), plan)
                board = plan_replay.moved({(x, y): c for y, row in enumerate(plan['board']) for x, c in enumerate(row)}, [tuple(map(int, c.split(','))) for c in plan['path']])
                cleared, left = [], dict(board)
                for batch in plan_replay.batches(board):
                    cleared.append(sum(left[cell] in types for cell in batch.cells))
                    left = plan_replay.fallen(left, batch.cells)
                want = dict(types=types, cleared=sum(cleared), of=sum(row.count(c) for row in plan['board'] for c in types), first_batch=cleared[0])
                self.assertEqual((plan['preferred'], 'first_live_kind' in plan), (want, False), plan)
                lines = ([f'\u5149 stays {plan["kept"]["stays"]}%'] if '--keep' in flags else []) + [f'{options.signs(types)} {want["cleared"]}/{want["of"]}']
                self.assertEqual(plan['warnings'][:len(lines)], lines, plan)
                self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])
        with patch.object(seam.spin_one.plan_replay, 'prefers', return_value='3 of 8 runes clear by the second count'):   # numbers that are not true, before any touch
            refused = self.app.plan(self.shot())['refused']
        self.assertEqual((refused['code'], refused['phone']), ('prefer_count', phone_texts.TOOLS['prefer_count']), refused)
        self.ruled({'--clear-all': 'w,d,most'})
        self.assertEqual(self.app.plan(*(frame(bars=None) for _ in range(3)))['refused']['code'], 'enemy_bar_unreadable')   # a sign that the enemy may be another one: a wish is no word about him
        self.assertEqual(self.word()['rules'], dict(line='most: \u6c34\u6697', open=False))
        plan = self.app.plan(self.shot())
        self.assertEqual((plan.get('first_live_kind'), plan['auto']['may_continue']), (None, True), plan)

    def test_as_many_combos_as_possible_is_never_to_check(self):
        """Work order 158, the owner's battle of 2026-12-26: `total most` alone, a sign (the HP bar ended), and Auto goes on after the wave step, as with a plain wave. With one more rule: `rules_check`."""
        for flags, line, open_ in (({'--total-combos': 'max'}, 'total most', False), ({'--total-combos': 'max', '--keep': 'f'}, 'total most \u00b7 keep: \u706b', True)):
            with self.subTest(line):
                self.ruled(flags)
                plan = self.go(self.shot(), self.shot())
                judged = self.judged(plan, self.shot(99, other_board()))
                self.assertEqual((judged['sub_wave'], judged['auto']['may_continue'], judged['rules']), ('ended', False, dict(line=line, open=open_)), judged)
                self.word()
                plan = self.app.plan(self.shot(60, other_board()))
                if open_:
                    self.check(plan)
                else:
                    self.assertEqual((plan.get('auto'), plan.get('rules_now')), (dict(may_continue=True, reason=None), dict(line=line, open=False)), plan)

    def test_a_rule_that_the_board_cannot_meet_is_named(self):
        """Work order 158, the owner's battle: `Clear ALL Dark` on a board with 1 Dark rune said four times `No path meets the rules of this wave.` The code stays `no_plan`; the text names the rule."""
        self.app.start()
        self.app.rules({'--total-combos': '10+', '--shield-rule': 'keep:6'})
        self.assertEqual({k: v for k, v in self.app.plan(self.shot())['refused'].items() if k in ('code', 'phone', 'again')}, dict(code='no_plan', phone='So many combos are not possible: this board can make 8 at most. Tap Rules.', again='look'))

    def test_the_question_about_the_icon_is_no_sign(self):
        """With `enemy_rule` as a sign no wave with a rule and an icon that the PC cannot name could be played by auto-wave: the question would open the rules, and the look at the rules takes
        the word about the icon away."""
        self.app.start(mode='auto-wave')
        self.app.rules(self.RULE)
        self.app.post('session/wave', dict(step='same'))
        for _ in range(2):
            answer = self.app.plan(self.shot())
            self.assertEqual((answer['refused']['code'], answer['rules_now']), ('enemy_rule', dict(line='total 5+', open=False)), answer)
            self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'auto_stopped')   # the echo of that stop is none either
            self.app.post('session/wave', dict(step='same'))
        plan = self.app.plan(self.shot(), wave_step=dict(step='same', icon_read='unknown'))
        self.assertEqual((plan['auto']['may_continue'], plan['rules_now']), (True, dict(line='total 5+', open=False)), plan)
        self.app.start()   # preview: the plan with the question about the icon
        self.app.rules(self.RULE)
        for _ in range(2):
            plan = self.app.plan(self.shot())
            self.assertEqual((plan['icon']['code'], len(plan['warnings']), plan['rules_now']), ('icon_unnamed', 1, dict(line='total 5+', open=False)), plan)

    def test_no_go_in_auto_wave_while_the_rules_are_to_check(self):
        """A sign that sets no stop: a request of another call that the service could not read. The plan of before it gets no GO."""
        self.ruled()
        plan = self.app.plan(self.shot())
        self.assertTrue(plan['auto']['may_continue'])
        with self.assertRaisesRegex(ValueError, '^400 .*unknown field'):
            self.app.post('session/wave', dict(step='same', rules='plain'))
        self.assertEqual((self.session.plan['id'], self.session.stop), (plan['plan'], None))
        answer = self.app.confirm(plan['plan'], self.shot)
        self.assertEqual(answer['go'], False)
        self.assertEqual((answer['refused']['code'], answer['auto']['code']), ('rules_check', 'rules_check'), answer)
        self.assertEqual((answer['rules_now'], 'rules' in answer), (dict(line='total 5+', open=True), False), answer)   # review 153, L11: a refused confirm says the rules too
        self.ruled()
        answer = self.app.confirm(self.app.plan(self.shot(60))['plan'], lambda: self.shot(75))   # a refused confirm that is the sign itself
        self.assertEqual((answer['refused']['code'], answer['rules_now']), ('wave_not_same', dict(line='total 5+', open=True)), answer)

    def test_a_wave_step_with_two_rules_that_cannot_go_together(self):
        """Work order 166 (review 158, L2): `Enemy read` of the app adds the rule of the enemy icon to the rules of the wave. Beside L shapes the answer was status 400 and a text for programmers on the
        bar; beside `first try most` the step was taken, and the solver refused each plan."""
        self.app.start(flags={'--l-groups': '3'})
        for flags, option, phone in (({'--l-groups': '3', '--first-wave-no': 'f'}, '--l-groups', 'L shapes go alone: clear the other rules first.'),
                                     ({'--first-combos': 'max', '--total-combos': '6+'}, '--first-combos', "'Try most' goes without a rule for 'Combos, whole move'."),
                                     ({'--first-wave-have': 'f', '--first-wave-no': 'f'}, '--first-wave-have', "One colour cannot be 'must clear' and 'never' in the first batch.")):
            with self.subTest(flags=flags):
                answer = self.app.post('session/wave', dict(step='same', flags=flags, icon_read='first_no:f'))
                self.assertEqual({k: answer['refused'][k] for k in ('code', 'option', 'phone', 'again', 'cells')}, dict(code='rules_refused', option=option, phone=phone, again='look', cells=[]), answer)
                self.assertEqual((self.session.flags, self.session.wave, self.session.stop), ({'--l-groups': '3'}, 1, None))   # nothing changed
        self.assertEqual(self.app.post('session/wave', dict(step='same', flags={'--first-wave-no': 'f'}))['flags'], {'--first-wave-no': 'f'})
        with self.assertRaisesRegex(ValueError, '^400 '):   # a flag that is not valid stays a request that is not valid
            self.app.post('session/wave', dict(step='same', flags={'--first-wave-no': 5}))
        self.assertTrue(self.app.post('session/start', dict(mode='preview', flags={'--first-wave-have': 'f', '--first-wave-no': 'f'}))['session'])   # a session start is as before

    def test_the_rules_in_the_answers_and_the_calls_of_before(self):
        """`rules` = `rules_now` = {line, open} in a session start, a wave step, `session/rules` and a result; a plan answer keeps its long list `rules` and has `rules_now`. The calls of before take
        what they took: a pair that `session/rules` refuses, a flag that the list does not offer."""
        old = {'--first-wave-have': 'f', '--first-wave-no': 'f', '--beam': '800'}
        now = dict(line='must: \u706b \u00b7 never 1st: \u706b \u00b7 other: 1', open=False)   # (work order 170: `--first-wave-no` has no row, and its own words all the same)
        started = self.app.post('session/start', dict(mode='preview', flags=old))
        self.assertEqual((started['rules'], started['rules_now']), (now, now), started)
        self.app.session = started['session']
        stepped = self.app.post('session/wave', dict(step='same', flags={'--first-combos': '3+'}))
        self.assertEqual((stepped['flags'], stepped['rules'], stepped['rules_now']), ({'--first-combos': '3+'}, dict(line='first 3+', open=False), dict(line='first 3+', open=False)), stepped)
        plan = self.app.plan(self.shot())
        self.assertEqual((type(plan['rules']), plan['rules_now']), (list, dict(line='first 3+', open=False)), plan)
        ticket = self.app.post('ticket', dict(plan=plan['plan']))
        self.assertEqual(set(ticket), {'ticket'})
        self.assertEqual(self.app.post('ticket', dict(plan='0' * 16))['refused']['code'], 'plan_gone')
        answer = self.app.confirm(plan['plan'], self.shot)
        self.assertNotIn('rules_now', answer)
        result = self.app.result(plan['plan'], None, touch='not_sent')
        self.assertEqual((result['rules'], result['rules_now']), (dict(line='first 3+', open=False), dict(line='first 3+', open=False)), result)
        refused = self.app.plan(self.shot(), flags={'--first-combos': '30+'})   # a refused plan has no long list
        self.assertEqual((refused['refused']['code'], refused['rules_now'], 'rules' in refused), ('no_plan', dict(line='first 3+', open=True), False), refused)   # and a refusal that is no question is a sign


class OldFrames(Http):
    """Review 120 round 1: an old picture never counts as a new capture. Its time stamp says that it is old: `capture` is one capture, which keeps its stamp however often it goes out. Work order 176: equal pixels with a
    newer stamp are a new capture of a screen on which nothing moves (test_still_screen.py)."""

    def start_plan(self):
        self.app.start(flags={'--first-combos': '3+'})
        return self.app.plan(frame())['plan']

    def test_a_live_frame_that_was_too_old_is_not_fresh_with_a_new_ticket(self):
        plan, kept = self.start_plan(), []

        def late():
            kept.append(self.capture())
            self.clock.forward(3.2)
            return kept[0]
        self.assertEqual(self.app.confirm(plan, late)['refused']['code'], 'capture_too_old')
        answer = self.app.confirm(plan, lambda: kept[0])
        self.assertEqual((answer['go'], answer['refused']['code'], answer['refused']['again']), (False, 'old_frame', 'fresh_frame'))
        self.assertIn('The time stamp of this frame is not newer', answer['refused']['text'])
        self.assertTrue(self.app.confirm(plan, frame)['go'])

    def test_a_frame_from_before_the_ticket(self):
        """The age comes from the time stamp of the picture: 4 s then. A picture that came before is found also when the phone says 0."""
        plan = self.start_plan()
        self.assertEqual(self.app.confirm(plan, frame, captured_ms_ago=4000)['refused']['code'], 'capture_too_old')
        asleep = self.capture()
        with self.assertRaisesRegex(ValueError, '^400 '):   # a request that is not valid counts too
            self.app.post('plan', dict(device='x'), [asleep])
        plan = self.app.plan(frame())['plan']
        self.assertEqual(self.app.confirm(plan, lambda: asleep, captured_ms_ago=0)['refused']['code'], 'old_frame')

    def test_the_same_result_picture_twice_never_settles(self):
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80)))
        after = self.capture(raw(filled(60), other_board()))
        self.assertFalse(self.app.result(plan, after)['settled'])
        self.clock.forward(1.5)
        answer = self.app.result(plan, after)
        self.assertEqual((answer['refused']['code'], answer['auto']['may_continue']), ('old_frame', False))
        answer = self.app.result(plan, again(after))   # a real second capture is judged, and auto-wave stays stopped until the step of the user
        self.assertEqual((answer['settled'], answer['wave'], answer['auto']['may_continue']), (True, 'same', False))

    def test_every_call_and_every_format(self):
        self.app.start(flags={'--first-combos': '3+'})
        one = self.capture()
        plan = self.app.plan(one)
        png = replay_client.taken(cv2.imencode('.png', drag.raw_frame(one))[1].tobytes(), one.stamp)
        self.assertEqual(self.app.plan(one)['refused']['code'], 'old_frame')
        self.assertEqual(self.app.plan(png)['refused']['code'], 'old_frame')   # the same capture in other bytes
        self.assertEqual(self.app.read(one)['refused']['code'], 'old_frame')
        kept = []
        plan = self.app.plan(frame())['plan']
        self.assertTrue(self.app.confirm(plan, lambda: kept.append(self.capture()) or kept[0])['go'])
        self.assertEqual(self.app.result(plan, kept[0])['refused']['code'], 'old_frame')
        self.app.start(flags={'--first-combos': '3+'})   # another session has its own memory
        self.assertIn('plan', self.app.plan(one))
        two = self.capture()
        self.assertEqual(self.app.plan(two, two)['refused']['code'], 'old_frame')   # twice in one request


class Arena(Http):
    """The read of a defender with the rules of the tools (spin_one.read_pending, status.wave_signal). The frames show the mark of the arena; the session never says `arena`."""

    def shot(self, percent=80, board=PLAIN):
        return raw(filled(percent, arena=True), board)

    def other(self):
        return frame(other_board(), bars='one_a100', art=200, arena=True)

    def code(self, answer):
        return (answer.get('refused') or {}).get('code', 'plan')

    def begin(self, **fields):
        self.app.start(**dict(dict(flags={'--first-combos': '3+'}), **fields))

    def play(self, before, after):
        """One move from the screen BEFORE; the answer of `result` for the screen AFTER."""
        return self.after(self.go(before, again(before)), after)

    def test_the_first_wave_needs_a_read_on_its_frame(self):
        for fields in ({}, dict(defender='unlisted'), dict(arena=True)):   # a name at the start of the session is a --defender on the command: no read
            self.begin(**fields)
            answer = self.app.plan(self.shot())
            self.assertEqual(self.code(answer), 'read_defender', fields)
            self.assertIn('the first wave of this battle was not read', answer['refused']['text'])
        self.app.post('session/wave', dict(step='same'))
        self.assertEqual(self.code(self.app.plan(self.shot())), 'read_defender')   # a step without a read
        self.assertEqual(self.code(self.app.post('session/wave', dict(step='next', defender='unlisted'))), 'read_not_recorded')   # a name without a frame
        self.assertEqual(self.session.wave, 1)
        with self.assertRaisesRegex(ValueError, '^400 .*step of its own'):
            self.app.plan(self.shot(), wave_step=dict(step='same', defender='unlisted'))
        self.assertEqual(self.code(self.app.plan(self.shot())), 'read_defender')
        read = self.app.read(self.shot())['read']
        self.assertEqual((read['defender'], read['signal']), ('unlisted', 'wave_changed=no wave_seen=1'))
        for _ in range(2):   # a plan alone is no move
            plan = self.app.plan(self.shot())
            self.assertEqual(self.code(plan), 'plan', plan)
        self.assertTrue(self.app.confirm(plan['plan'], self.shot)['go'])

    def test_the_answer_of_a_wave_step_has_the_fields_of_the_table(self):
        """Issue #107: the app needs `flags` there, and an answer without it is a broken answer. The table of PROTOCOL.md has each field, and which ones come with a read only."""
        text = (HERE / 'PROTOCOL.md').read_text(encoding='utf-8')
        rows = [row.split('|')[1:3] for row in text[text.index('The answer (work order 138: one table'):].split('\n\n')[1].splitlines()[2:]]
        of_a_read, always = ({name for names, content in rows for name in re.findall(r'`(\w+)`', names) if content.strip().startswith('only') == only} for only in (True, False))
        self.assertTrue({'wave', 'mode', 'flags', 'auto'} <= always and 'read' in of_a_read, rows)
        for mode in MODES:
            self.app.start()
            step = self.app.post('session/wave', dict(step='next', mode=mode, flags={'--total-combos': '5+'}))
            self.assertEqual(set(step), always)
            self.assertEqual((step['wave'], step['mode'], step['flags'], step['auto'] and step['auto']['may_continue']), (2, mode, {'--total-combos': '5+'}, None if mode == 'preview' else True))
            read = self.app.read(self.shot())
            self.assertEqual(set(read), always | of_a_read | {'frame_ids', 'line'})
            self.assertEqual((set(read['read']), read['read']['defender'], read['flags']), ({'defender', 'signal', 'icon', 'lines'}, 'unlisted', {'--total-combos': '5+'}))

    def test_a_read_counts_on_a_settled_battle_screen_only(self):
        for screen in (dict(dialog=['ok']), dict(transition=True), dict(result=True), dict(hp=None)):
            with self.subTest(screen):
                type(self).screen = {}
                self.begin()
                type(self).screen = screen
                answer = self.app.read(self.shot(), step='next')
                self.assertEqual(self.code(answer), 'read_not_recorded')
                self.assertIn('READ_NOT_RECORDED: ', answer['refused']['text'])
                type(self).screen = {}
                self.assertEqual((self.session.wave, self.session.defender), (1, None))
                self.assertEqual(self.code(self.app.plan(self.shot())), 'read_defender')
        with self.assertRaisesRegex(ValueError, '^400 '):
            self.app.read(self.shot(), 'no such defender')

    def test_the_same_wave_goes_on_and_a_new_wave_needs_a_read(self):
        self.begin()
        self.app.read(self.shot())
        answer = self.play(self.shot(), self.shot(60, other_board()))
        self.assertEqual((answer['wave'], answer['signal'], answer['read_defender']), ('same', 'wave_changed=no wave_seen=1', False))
        answer = self.play(self.shot(60, other_board()), self.other())
        self.assertEqual((answer['wave'], answer['read_defender']), ('changed', True))
        self.assertEqual(self.code(self.app.plan(self.other())), 'wave_step')
        self.app.post('session/wave', dict(step='next'))   # the step without the read opens nothing
        self.assertEqual(self.code(self.app.plan(self.other())), 'read_defender')
        self.app.read(self.other())
        self.assertEqual(self.code(self.app.plan(self.other())), 'plan')

    def test_a_wave_that_ended_outside_the_service_needs_a_read(self):
        """Work order 126 (issue #83): the state of the run folder has no mark of a kill by hand. The planning frame is compared with the last judged frame, as spin.sh does it."""
        self.begin()
        self.app.read(self.shot())
        answer = self.app.plan(self.other())   # another enemy than the one that was read: no result of the service lies between
        self.assertEqual(self.code(answer), 'read_defender', answer)
        self.assertIn('the planning capture does not show the enemy of the last judged frame', answer['refused']['text'])
        self.assertEqual(self.code(self.app.plan(self.other())), 'read_defender')   # every planning frame, until the read
        self.assertEqual(self.code(self.app.plan(self.shot())), 'plan')            # the enemy that was read: nothing was written by the stop
        self.app.read(self.other())
        self.assertEqual(self.code(self.app.plan(self.other())), 'plan')
        answer = self.play(self.other(), frame(other_board(2), bars='one_a100', art=200, arena=True))   # a move without damage: the result frame is the last judged one
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['read_defender']), ('same', 'unknown', False), answer)
        self.assertEqual(self.code(self.app.plan(self.shot())), 'read_defender')

    def test_a_defender_without_a_readable_bar_goes_on_with_the_same_picture_only(self):
        """Review 126 (Medium): no HP bar is found on the frame of the read and none on the planning frame (a defender behind a shield effect). Between the two picture limits a known
        and equal icon let the plan pass (two different defenders behind the same shield: sat-1212/b2 wave 2 and sat-1212/b5 wave 3). Now only the same picture passes."""
        def hidden(rows=0, board=PLAIN):
            out = drag.raw_frame(frame(bars=None, arena=True)).copy()
            out[150:150 + round(rows * 290 / 14)] = 230   # the first ROWS of the 14 grid rows of the enemy picture show something else
            return raw(out, board)
        self.begin()
        self.app.read(hidden())
        state = wave_change.load_state(self.session.folder)
        self.assertEqual((state['fp']['bars'], state['icon']), ([], 'unknown'))
        wave_change.save_state(self.session.folder, dict(state, icon='light_cross'))   # the grey fixture picture has no icon: the label of the read is said to be known
        with patch.object(wave_change, 'icon_of', return_value='light_cross'):
            self.assertEqual(self.code(self.app.plan(hidden())), 'plan')
            self.assertEqual(self.code(self.app.plan(hidden(2))), 'plan')        # an idle animation: a share of SAME_SHARE or less
            answer = self.app.plan(hidden(3))                                    # between the limits, the same known icon
            self.assertEqual(self.code(answer), 'read_defender', answer)
            self.assertIn('no HP bar is found on either frame', answer['refused']['text'])
            self.assertRegex(answer['refused']['text'], r'picture share 0\.2\d\d; skill icon `light_cross`, before `light_cross`')
            self.assertEqual(self.code(self.app.plan(hidden())), 'plan')         # nothing was written by the stop
            self.app.read(hidden(3))                                             # the read step makes that frame the last judged one
            wave_change.save_state(self.session.folder, dict(wave_change.load_state(self.session.folder), icon='light_cross'))
            self.assertEqual(self.code(self.app.plan(hidden(3))), 'plan')
            self.assertEqual(self.code(self.app.plan(hidden())), 'read_defender')

    def test_a_refilled_bar_asks_for_a_read_in_the_arena_only(self):
        self.begin()
        self.app.read(self.shot())
        answer = self.play(self.shot(), self.shot(100, other_board()))
        self.assertEqual((answer['wave'], answer['signal'], answer['read_defender']), ('unknown', 'wave_changed=unsure bar_changed=yes sub_wave=ended wave_seen=1', True))   # work order 126: the HP-bar answer is on the line of the tools
        self.assertEqual(self.code(self.app.plan(self.shot(100, other_board()))), 'read_defender')
        self.begin()   # a stage: the second bar of one enemy
        answer = self.play(raw(filled(80)), raw(filled(100), other_board()))
        self.assertEqual((answer['wave'], answer['signal']), ('unknown', 'wave_changed=no bar_changed=yes sub_wave=ended wave_seen=1'))   # work order 138, point 11: the tools say `no`; the service does not know after an ended bar
        self.assertEqual(self.code(self.app.plan(raw(filled(100), other_board()))), 'hp_bar_ended')
        self.assertEqual(self.code(self.app.plan(raw(filled(100), other_board()), wave_step=dict(step='same'))), 'plan')

    def test_auto_wave_in_the_arena(self):
        self.begin(mode='auto-wave')
        self.assertEqual(self.code(self.app.plan(self.shot())), 'read_defender')
        self.assertTrue(self.app.read(self.shot())['auto']['may_continue'])
        answer = self.play(self.shot(), self.shot(60, other_board()))
        self.assertTrue(answer['auto']['may_continue'], answer)
        answer = self.play(self.shot(60, other_board()), self.shot(100))
        self.assertIn('the wave is unknown', answer['auto']['reason'])
        self.assertEqual(self.code(self.app.plan(self.shot(100))), 'auto_stopped')
        self.app.read(self.shot(100))
        self.assertEqual(self.code(self.app.plan(self.other())), 'rules_check')   # work order 154: this session has a rule (`first 3+`), and the bar that was full again was a sign. The read alone is no look at the rules
        self.app.read(self.shot(100), flags={'--first-combos': '3+'})   # the read with the rules of the wave, as spin.sh takes both in one command
        self.assertEqual(self.code(self.app.plan(self.other())), 'wave_not_same')   # another enemy than the one that was read

    def test_the_skill_icon_is_no_witness_in_auto_wave(self):
        """Review 130 (the decision of the commander): round 1 took a known and equal skill icon as the proof of the same defender when the picture of the live frame had moved by a share between the
        two limits. No second reading decides now: the live frame is refused with any icon, the service asks for another one, and the picture of the planning frame gets the GO."""
        moved = drag.raw_frame(self.shot(100)).copy()
        moved[150:212] = 230   # 3 of the 14 rows of the enemy picture
        self.assertEqual(wave_change.judge_frames(drag.raw_frame(self.shot(100)), moved, arena=True, moved=False).code, 'between')
        self.begin(mode='auto-wave')
        self.app.read(self.shot(100))
        plan = self.app.plan(self.shot(100))['plan']
        with patch.object(wave_change, 'icon_of', return_value='shock'):
            answer = self.app.confirm(plan, lambda: raw(moved))
        self.assertEqual((answer['go'], answer['refused']['code'], answer['again']['code'], answer['auto']['may_continue']), (False, 'wave_not_same', 'picture_moves', False), answer)
        self.assertIn('between the idle limit', answer['refused']['text'])
        self.assertTrue(self.app.confirm(plan, lambda: self.shot(100))['go'])

    def test_the_text_of_the_screen_decides_as_in_status(self):
        """The pictures say `same`; the text says dialog, banner or result. The state of the run folder and the next plan are those of the tools."""
        for screen, why in ((dict(dialog=['ok']), 'a move was sent and no frame after it was judged'), (dict(transition=True), 'the move before ended with'), (dict(result=True), 'ended on its result screen')):
            with self.subTest(why):
                type(self).screen = {}
                self.begin()
                self.app.read(self.shot())
                plan = self.go(self.shot(), self.shot())
                after = self.shot(60, other_board())
                with tempfile.TemporaryDirectory() as tmp:   # what status.py makes of the same frame
                    wave_change.save_state(tmp, wave_change.load_state(self.session.folder))
                    status.wave_signal(tmp, drag.raw_frame(after), self.session.move['frame'], dict(SCREEN, **screen), seam.screen_state(drag.raw_frame(after), dict(SCREEN, **screen)), arena=True)
                    wanted = wave_change.unread(tmp)
                type(self).screen = screen
                answer = self.after(plan, after)
                self.assertEqual((answer['wave'], answer['read_defender']), ('unknown', True))
                self.assertIn(why, wanted)
                self.assertEqual(wave_change.unread(self.session.folder), wanted)
                type(self).screen = {}
                self.assertEqual(self.code(self.app.plan(self.shot(60, other_board()))), 'read_defender')
        self.app.read(self.other(), step='next')   # the first wave of the next battle in the same session
        self.assertEqual(self.code(self.app.plan(self.other())), 'plan')

    def test_a_move_without_a_judged_frame_leaves_the_next_one_refused(self):
        self.begin()
        self.app.read(self.shot())
        plan = self.go(self.shot(), self.shot())
        self.assertEqual(self.code(self.app.plan(self.shot(60, other_board()))), 'result_missing')
        self.app.post('session/wave', dict(step='same'))
        self.assertEqual(self.code(self.app.plan(self.shot(60, other_board()))), 'read_defender')
        self.begin()
        self.app.read(self.shot())
        plan = self.go(self.shot(), self.shot())
        self.app.result(plan, None, touch='not_sent')   # refused before the touch: the read stays
        self.assertEqual(self.code(self.app.plan(self.shot())), 'plan')

    def test_the_screen_has_the_name_that_status_gives_it(self):
        dark = drag.raw_frame(frame(PLAIN // 4, arena=True))
        for picture in (drag.raw_frame(self.shot()), dark):
            for screen in ({}, dict(dialog=['ok']), dict(transition=True), dict(result=True), dict(hp=None), dict(warnings=None)):
                data = dict(SCREEN, **screen)
                with patch.object(turn, 'scan', return_value=data):
                    line = status.build(picture, None)
                self.assertIn(f' screen={seam.screen_state(picture, data)} ', line)


class Icons(Http):
    """Work order 138, points 1 to 4 and 6: the field `icon`, the choices, the strict reading after `unlisted`, and the icon before the search. The icons are the tracked examples of defender.py."""
    UNNAMED = dict(label='unknown', flags={}, stop=True, code='icon_unnamed', phone=phone_texts.ICONS['icon_unnamed'])
    FLOOR = dict(label='combo_floor:5', flags={'--total-combos': '5+'}, stop=False, code='icon_uncovered', phone=phone_texts.ICONS['icon_uncovered'])
    SENTENCE = 'the enemy icon reads `combo_floor:5` (its rule: --total-combos=5+) and the flags of this wave do not cover it: read the enemy text and set the flags'

    def shot(self, name=None, side=None, arena=False):
        picture = filled(80, arena=arena)
        return raw(with_icon(picture, name, side) if name else picture)

    def open(self, answer):
        """(the code of the refusal, the code of its field `icon`) of an answer, or `plan`."""
        refused = answer.get('refused')
        return (refused['code'], (refused.get('icon') or {}).get('code')) if refused else 'plan'

    def test_a_plan_says_how_the_service_reads_the_icon(self):
        self.app.start()
        plan = self.app.plan(self.shot('combo5'))
        self.assertEqual((plan['icon'], plan['enemy_icon'], plan['warnings']), (self.FLOOR, 'combo_floor:5', [self.SENTENCE]), plan)   # the sentence of before, for the app of work order 132
        covered = self.app.plan(self.shot('combo5'), wave_step=dict(step='same', flags=plan['icon']['flags']))   # the flags of the field are what a wave step takes
        self.assertEqual((covered['icon'], covered['warnings']), (dict(self.FLOOR, code=None, phone=None), []), covered)
        self.assertGreaterEqual(covered['combos'], 5)
        plain = self.app.plan(self.shot())   # the fixture without an icon
        self.assertEqual((plain['icon'], plain['warnings']), (self.UNNAMED, ['the enemy icon reads `unknown` and the flags of this wave do not cover it: read the enemy text and set the flags']), plain)
        said = self.app.plan(self.shot(), wave_step=dict(step='same', icon_read='unknown'))
        self.assertEqual((said['icon'], said['warnings']), (dict(self.UNNAMED, code=None, phone=None), []), said)

    def test_auto_wave_refuses_with_the_code_of_before_and_says_which_question_is_open(self):
        self.app.start(mode='auto-wave')
        refused = self.app.plan(self.shot())['refused']
        self.assertEqual({k: refused[k] for k in ('code', 'again', 'cells', 'icon', 'phone')}, dict(code='enemy_rule', again='look', cells=[], icon=self.UNNAMED, phone=phone_texts.ICONS['icon_unnamed']), refused)
        self.assertEqual(refused['text'], 'the enemy icon reads `unknown` and the flags of this wave do not cover it: read the enemy text and set the flags, or say icon_read "unknown" in a wave step')
        self.app.post('session/wave', dict(step='same'))
        refused = self.app.plan(self.shot('combo5'))['refused']
        self.assertEqual({k: refused[k] for k in ('code', 'icon', 'phone', 'text')}, dict(code='enemy_rule', icon=self.FLOOR, phone=phone_texts.ICONS['icon_uncovered'], text=self.SENTENCE), refused)
        self.assertEqual(self.session.stop.code, 'enemy_rule')   # the stop of auto-wave has the code that the app knows
        self.app.post('session/wave', dict(step='same', icon_read='combo_floor:5'))
        self.assertEqual(self.open(self.app.plan(self.shot('combo5'))), ('enemy_rule', 'icon_uncovered'))   # negative: the word opens no icon that the PC can name (before this order it did)
        self.app.post('session/wave', dict(step='same', flags={'--total-combos': '5+'}))
        plan = self.app.plan(self.shot('combo5'))
        self.assertEqual((self.open(plan), plan['auto']['may_continue'], plan['icon']['code']), ('plan', True, None), plan)

    def test_an_icon_for_which_the_tools_stop_stays_closed_in_auto_wave(self):
        shot = lambda: self.shot('hourglass', 'side_com6')   # noqa: E731
        self.app.start(mode='auto-wave')
        refused = self.app.plan(shot())['refused']
        self.assertEqual((refused['code'], refused['icon']), ('enemy_rule', dict(label='time_cut+combo_floor:6@side', flags={'--total-combos': '6+'}, stop=True, code='icon_stops', phone=phone_texts.ICONS['icon_stops'])), refused)
        self.assertTrue(refused['text'].startswith('the enemy icon reads `time_cut+combo_floor:6@side` (its rule: --total-combos=6+) and the flags of this wave do not cover it: '), refused['text'])
        self.assertNotIn('icon_read', refused['text'])
        for step in (dict(flags={'--total-combos': '6+'}), dict(icon_read='time_cut+combo_floor:6@side'), dict(flags={'--total-combos': '6+'}, icon_read='time_cut+combo_floor:6@side')):
            self.app.post('session/wave', dict(step='same', **step))
            self.assertEqual(self.open(self.app.plan(shot())), ('enemy_rule', 'icon_stops'), step)
        plan = self.app.plan(shot(), wave_step=dict(step='same', mode='preview'))   # preview: the user sees the path and the words
        self.assertEqual((self.open(plan), plan['icon']['code'], len(plan['warnings'])), ('plan', 'icon_stops', 1), plan)

    def test_auto_wave_judges_the_icon_before_the_search(self):
        """Point 4. A refusal about the icon comes without a search; what the tools refuse before a search comes first, as before; a wave whose icon is covered is searched as before."""
        self.app.start(mode='auto-wave')
        answer = self.app.plan(self.shot())
        self.assertEqual(self.open(answer), ('enemy_rule', 'icon_unnamed'))
        self.assertNotIn('search', answer)
        self.assertNotIn('solve', answer['ms'])
        self.assertEqual([what for what, *_ in self.bridge.seam.pool.take_calls() if what == 'solve'], [])
        self.assertNotIn('run', vars(self.bridge.seam.pool))   # the look at the first search is gone after each plan
        self.app.post('session/wave', dict(step='same'))
        special = PLAIN.copy()
        special[90:180, 180:270] = np.random.default_rng(3).integers(0, 255, (90, 90, 3), np.uint8)
        answer = self.app.plan(raw(filled(80), special))   # an unknown rune AND an icon that is not covered: the reading of the board speaks first, as before
        self.assertEqual((answer['refused']['code'], answer['refused']['cells']), ('unknown_rune', ['2,1']), answer)
        self.app.start(mode='auto-wave')
        self.assertEqual(self.open(self.app.plan(self.shot('combo5', arena=True))), ('read_defender', 'icon_uncovered'))   # the arena: the read first
        self.app.start(mode='auto-wave')
        self.app.post('session/wave', dict(step='same', icon_read='unknown'))
        answer = self.app.plan(self.shot())
        self.assertEqual((self.open(answer), answer['search']['ran'], answer['auto']['may_continue']), ('plan', 'full', True), answer)
        self.assertGreater(answer['ms']['solve'], 0)
        self.app.start()   # preview: the path first, the words with it
        answer = self.app.plan(self.shot())
        self.assertEqual((self.open(answer), 'search' in answer, answer['icon']['code']), ('plan', True, 'icon_unnamed'), answer)

    def test_a_read_with_unlisted_keeps_the_reading_of_a_named_icon(self):
        """Point 1 (review 132: 312 of 415 recorded arena planning pictures have a named rule or stop icon, and auto-wave played them after `unlisted`)."""
        shot = lambda name='combo5', side=None: self.shot(name, side, arena=True)   # noqa: E731
        self.app.start(mode='auto-wave')
        first = self.app.plan(shot())['refused']
        self.assertEqual((first['code'], first['icon'], [c['defender'] for c in first['choices']]), ('read_defender', self.FLOOR, ['combo-side-mark', 'combo-shield-8']), first)
        read = self.app.read(shot())
        self.assertEqual((read['read']['icon'], read['read']['defender'], read['icon'], read['choices']), ('combo_floor:5', 'unlisted', self.FLOOR, first['choices']), read)   # `read.icon` is the label, as before
        self.assertEqual(self.open(self.app.plan(shot())), ('enemy_rule', 'icon_uncovered'))   # before this order: a plan with may_continue true
        self.app.post('session/wave', dict(step='same', icon_read='combo_floor:5'))
        self.assertEqual(self.open(self.app.plan(shot())), ('enemy_rule', 'icon_uncovered'))
        self.app.post('session/wave', dict(step='same', flags=read['choices'][0]['flags']))   # the rule of a choice, as flags of the wave
        plan = self.app.plan(shot())
        self.assertEqual((self.open(plan), plan['auto']['may_continue']), ('plan', True), plan)
        self.assertGreaterEqual(plan['combos'], 5)
        self.app.start(mode='auto-wave')   # an icon for which the tools stop: closed after `unlisted`, with any flags
        self.app.read(shot('hourglass', 'side_com6'), flags={'--total-combos': '6+'})
        self.assertEqual(self.open(self.app.plan(shot('hourglass', 'side_com6'))), ('enemy_rule', 'icon_stops'))
        self.app.start(mode='auto-wave')   # an icon that the PC cannot name: the read answers it, as before
        self.assertIsNone(self.app.read(self.shot(arena=True))['icon']['code'])
        self.assertEqual(self.open(self.app.plan(self.shot(arena=True))), 'plan')
        self.app.start()   # preview after `unlisted`: the path, and the words that were missing before this order
        self.app.read(shot())
        plan = self.app.plan(shot())
        self.assertEqual((plan['icon'], plan['warnings']), (self.FLOOR, [self.SENTENCE]), plan)

    def test_a_name_without_a_recorded_read_opens_nothing(self):
        """Negative, point 1: `defender` at the start of a session is only a name (PROTOCOL.md). Before this order it opened every icon, on a stage too."""
        for name in ('unlisted', 'combo-side-mark'):
            self.app.start(mode='auto-wave', defender=name, flags={'--total-combos': '5+'})
            self.assertEqual((self.session.defender, self.session.read), (name, False))
            self.assertEqual(self.open(self.app.plan(self.shot('combo5')))[0], 'read_defender', name)   # the tools ask for the read of a named defender, on any screen
            self.assertEqual(rules.icon_question(defender.read(drag.raw_frame(self.shot('hourglass', 'side_com6'))), self.session.flags, None, self.session.defender if self.session.read else None)[0], 'icon_stops')
        self.app.start(mode='auto-wave')
        self.app.read(self.shot(arena=True))
        self.app.post('session/wave', dict(step='next', defender=None))   # the next wave without a read
        self.assertFalse(self.session.read)

    def test_a_named_entry_opens_the_icon_only_with_its_rule(self):
        shot = lambda name='combo5', side=None: self.shot(name, side, arena=True)   # noqa: E731
        self.app.start(mode='auto-wave')
        read = self.app.read(shot(), defender='combo-side-mark')
        self.assertEqual((read['read']['defender'], read['icon']['code']), ('combo-side-mark', 'icon_uncovered'), read)
        refused = self.app.plan(shot())['refused']
        self.assertEqual((refused['code'], refused['icon']['code']), ('enemy_rule', 'icon_uncovered'), refused)
        self.assertIn('the defender `combo-side-mark` of the list was named', refused['text'])
        self.assertIn('--total-combos=N+', refused['text'])
        read = self.app.read(shot(), defender='combo-side-mark', flags={'--total-combos': '5+'})
        self.assertIsNone(read['icon']['code'])
        plan = self.app.plan(shot())
        self.assertEqual((self.open(plan), plan['auto']['may_continue']), ('plan', True), plan)
        self.app.start(mode='auto-wave')   # negative: an entry that says nothing about the hourglass does not open its stop
        self.app.read(shot('hourglass', 'side_com6'), defender='combo-side-mark', flags={'--total-combos': '6+'})
        refused = self.app.plan(shot('hourglass', 'side_com6'))['refused']
        self.assertEqual((refused['code'], refused['icon']['code']), ('enemy_rule', 'icon_stops'), refused)
        self.assertIn('the entry is not about it', refused['text'])

    def test_an_entry_about_another_icon_does_not_close_the_question(self):
        """Review 138, L2, its case over HTTP (recorded: arena-1209/dry6): the icon reads `five_colour`, and the read names `tsukuyomi` with its own rule `--first-wave-no=d`. The entry is about
        another icon (`first_no:*`), so it speaks against no demand of this one. Before: a plan with `may_continue: true` and a GO."""
        shot = lambda: self.shot('shield5_a', arena=True)   # noqa: E731
        self.app.start(mode='auto-wave')
        read = self.app.read(shot(), defender='tsukuyomi', flags={'--first-wave-no': 'd'})
        self.assertEqual((read['read']['icon'], read['read']['defender'], read['icon']['code'], [c['defender'] for c in read['choices']]), ('five_colour', 'tsukuyomi', 'icon_uncovered', ['n-colour-shield']), read)
        answer = self.app.plan(shot())
        self.assertEqual(self.open(answer), ('enemy_rule', 'icon_uncovered'), answer)
        self.assertIn('--first-wave-have=w,f,g,l,d', answer['refused']['text'])
        self.assertNotIn('search', answer)
        read = self.app.read(shot(), defender='n-colour-shield', flags={'--first-wave-have': 'w,f,g,l,d'})   # the entry that fits the icon, with its rule: nothing is open
        self.assertIsNone(read['icon']['code'], read)

    def test_a_choice_is_no_new_way_in(self):
        """Negative, point 3: a choice is a `defender` and `flags` that `session/wave` took before. The name alone records nothing, a name that is not in the list is refused, and the read of a
        named entry is recorded on a settled battle screen only."""
        shot = lambda: self.shot('combo5', arena=True)   # noqa: E731
        self.app.start()
        choice = self.app.plan(shot())['refused']['choices'][0]
        self.assertEqual(self.open(self.app.post('session/wave', dict(step='same', defender=choice['defender'], flags=choice['flags']))), ('read_not_recorded', None))
        self.assertEqual(self.open(self.app.plan(shot())), ('read_defender', 'icon_uncovered'))
        with self.assertRaisesRegex(ValueError, '^400 .*defender'):
            self.app.read(shot(), defender='combo-side-mark-2')
        with self.assertRaisesRegex(ValueError, '^400 .*step of its own'):
            self.app.plan(shot(), wave_step=dict(step='same', defender=choice['defender'], flags=choice['flags']))
        type(self).screen = dict(dialog=['ok'])
        self.assertEqual(self.open(self.app.read(shot(), defender=choice['defender'], flags={'--total-combos': '5+'})), ('read_not_recorded', None))
        type(self).screen = {}
        self.assertEqual((self.session.defender, self.session.read, self.session.flags), (None, False, {}))
        self.assertEqual(self.open(self.app.plan(shot())), ('read_defender', 'icon_uncovered'))


class Word(Http):
    """Work order 138, point 5, after review 138 (H1): `icon_read` is the word of ONE wave step, as before work order 138. A step that does not say it has no word, and between two steps the
    service only takes the word away, by its own signs. The app of work order 137 drops its own word at signs that the service never sees (a Stop of the user, who can play by hand after it; an
    answer that was lost; a fault of the app) and then leaves the field out of its next step: the next plan of auto-wave must ask about the icon again. `then` makes the step `same` into
    auto-wave and asks for a plan: `kept` is a plan, `dropped` is the question of the service (`enemy_rule`)."""

    def shot(self, percent=80, board=PLAIN, **look):
        return raw(filled(percent, **look), board)

    def then(self, picture=None, **step):
        """The step `same` into auto-wave (it says the word only when STEP has `icon_read`), then a plan on PICTURE: `kept` or `dropped`."""
        self.app.post('session/wave', dict(dict(step='same', mode='auto-wave'), **step))
        answer = self.app.plan(picture or self.shot())
        if 'plan' in answer:
            self.assertEqual((answer['auto']['may_continue'], answer['icon']['code']), (True, None), answer)
            return 'kept'
        self.assertEqual((answer['refused']['code'], answer['refused']['icon']['code'], answer['auto']['may_continue']), ('enemy_rule', 'icon_unnamed', False), answer)
        return 'dropped'

    def late(self):
        self.clock.forward(3.01)
        return self.shot()

    def log(self):
        return (self.session.folder / 'actions.log').read_text(encoding='utf-8')

    def test_a_stop_of_the_user_at_rest_and_then_auto(self):
        """Review 138, H1, case 1, the requests of the app of work order 137: Plan (the warning), Enemy read and Yes, a Stop at rest (the app drops its word and sends NOTHING), Auto (the
        step without `icon_read`). The first version of this order gave a plan with `may_continue: true` and a GO there."""
        self.app.start()
        self.assertEqual(self.app.plan(self.shot())['icon']['code'], 'icon_unnamed')
        self.app.post('session/wave', dict(step='same', mode='preview', icon_read='unknown'))   # Enemy read, Yes
        self.assertEqual(self.session.icon, 'unknown')
        self.assertEqual(self.then(), 'dropped')   # Auto after the Stop: the service asks again
        self.assertIn('icon_read `unknown` is dropped: a wave step `same` that does not say it', self.log())
        self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'auto_stopped')   # and no plan after the question without a step
        self.assertEqual(self.then(), 'dropped')   # Auto again, still without the word
        self.assertEqual(self.then(icon_read='unknown'), 'kept')   # Enemy read, Yes, Auto: the word is said again

    def test_a_move_by_hand_after_a_stop_and_then_auto(self):
        """Review 138, H1, case 2 (work order 137, decision 7): Auto with the word, one clean move, a Stop, a move by hand that kills, Auto. The planning frame shows ANOTHER enemy picture, a
        full bar and another board; the wave step cleared the last frame, so no picture is compared: only the question about the icon stands between this enemy and a GO."""
        self.auto()
        plan = self.go(self.shot(), self.shot())
        answer = self.judged(plan, self.shot(60, other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']['may_continue']), ('same', 'same', True), answer)
        other = lambda: raw(filled(100, art=200), other_board(2))   # noqa: E731
        self.assertEqual(self.then(other()), 'dropped')
        self.assertIsNone(self.session.plan)
        self.assertEqual(self.app.post('ticket', dict(plan='0' * 16))['refused']['code'], 'plan_gone')   # nothing is open for a confirm

    def test_a_stop_of_the_user_at_rest_and_then_plan(self):
        """Review 138, H1, case 3: after the Stop the tap on Plan sends the step `same`, preview, without the word (so that the service forgets it too), and the plan asks again."""
        self.app.start()
        self.app.post('session/wave', dict(step='same', icon_read='unknown'))
        self.assertEqual((self.app.plan(self.shot())['icon']['code'], self.session.icon), (None, 'unknown'))
        plan = self.app.plan(self.shot(), wave_step=dict(step='same', mode='preview'))
        self.assertEqual((plan['icon']['code'], plan['icon']['phone'], len(plan['warnings'])), ('icon_unnamed', phone_texts.ICONS['icon_unnamed'], 1), plan)
        self.assertIsNone(self.session.icon)

    def test_the_word_again_at_each_step_is_the_way_of_the_app(self):
        """The app of today says the word again at each step while its own list says that it counts: a plan each time, as before work order 138."""
        self.auto()
        self.assertEqual(self.then(icon_read='unknown'), 'kept')
        self.app.post('session/wave', dict(step='same', mode='preview', icon_read='unknown'))   # Plan in preview, then Auto again
        self.assertIsNone(self.app.plan(self.shot())['icon']['code'])
        self.assertEqual(self.then(icon_read='unknown'), 'kept')
        self.assertIn('icon_read=unknown', self.log())
        self.assertEqual(self.then(), 'dropped')   # and the first step that leaves it out ends it

    def test_a_refusal_that_says_nothing_about_the_enemy_keeps_the_word(self):
        """Between two steps: the refusals of rules.KEEPS_WORD do not take the word away. Preview shows it over HTTP (the next plan has no question); in auto-wave each refusal is also a stop."""
        self.app.start()
        self.app.post('session/wave', dict(step='same', icon_read='unknown'))
        plan = self.app.plan(self.shot())['plan']
        self.assertEqual(self.app.confirm(plan, self.late)['refused']['code'], 'capture_too_old')
        self.assertEqual(self.app.post('ticket', dict(plan='0' * 16))['refused']['code'], 'plan_gone')
        self.assertEqual((self.app.plan(self.shot())['icon']['code'], self.session.icon), (None, 'unknown'))
        self.auto()
        plan = self.app.plan(self.shot())['plan']
        answer = self.app.confirm(plan, self.late)
        self.assertEqual((answer['refused']['code'], answer['auto']['may_continue'], self.session.icon), ('capture_too_old', False, 'unknown'), answer)   # auto-wave has stopped, as after each refusal
        self.assertEqual(self.then(), 'dropped')   # the step that ends the stop must say the word (review 138, H1)
        self.assertEqual(self.then(icon_read='unknown'), 'kept')

    def test_a_whole_move_keeps_the_word(self):
        self.auto()
        plan = self.go(self.shot(), self.shot())
        answer = self.judged(plan, self.shot(60, other_board()))
        self.assertTrue(answer['auto']['may_continue'], answer)
        following = self.app.plan(frame=answer['frame_ids'][-1])   # no step between the turns of auto-wave: the word of the step that started it counts on
        self.assertEqual((following['auto']['may_continue'], following['icon']['code']), (True, None), following)

    def test_a_second_live_frame_that_shows_the_enemy_keeps_the_word(self):
        """Work order 130: the service asks for another capture of the same screen. The word waits for the GO of that live frame. Every other way goes through a stop of auto-wave (review 138,
        L1 (i)): a plan without a step is refused and takes the word away, and a step must say the word again."""
        hidden = lambda: frame(PLAIN, bars=None)   # noqa: E731
        self.auto()
        plan = self.app.plan(self.shot())['plan']
        self.assertEqual(self.app.confirm(plan, hidden)['again']['code'], 'bar_hidden')
        self.assertEqual(self.session.icon, 'unknown')
        self.assertTrue(self.app.confirm(plan, self.shot)['go'])
        answer = self.judged(plan, self.shot(60, other_board()))
        self.assertTrue(answer['auto']['may_continue'], answer)
        self.assertIsNone(self.app.plan(frame=answer['frame_ids'][-1])['icon']['code'])
        self.auto()
        plan = self.app.plan(self.shot())['plan']
        self.assertEqual(self.app.confirm(plan, hidden)['again']['code'], 'bar_hidden')
        self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'auto_stopped')   # the app did not send the second live frame: the enemy was not seen again
        self.assertIsNone(self.session.icon)
        self.assertEqual(self.then(), 'dropped')

    def test_a_path_that_was_not_played_is_behind_a_stop(self):
        """Review 138, L1 (iii): `not_sent` says nothing about the enemy, so the word is not dropped at once. Auto-wave has stopped: a plan without a step is refused (and that takes the
        word away), and the step that ends the stop must say the word."""
        self.auto()
        plan = self.go(self.shot(), self.shot())
        answer = self.app.result(plan, None, touch='not_sent')
        self.assertEqual((answer['auto']['code'], answer['auto']['may_continue'], self.session.icon), ('not_played', False, 'unknown'), answer)
        self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'auto_stopped')
        self.assertIsNone(self.session.icon)
        self.assertEqual(self.then(), 'dropped')

    def test_each_sign_of_another_enemy_or_another_phase_drops_the_word(self):
        """Negative, point 5: the signs of the order (an HP-bar answer that is not `same`, `wave_not_same`, a bar that cannot be read, each stop after a move, a step `next`, a new session)."""
        def after_a_move(before, after, expect):
            plan = self.go(self.shot(before), self.shot(before))
            answer = self.judged(plan, after)
            self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']['may_continue']), (*expect, False), answer)
        cases = {
            'the HP bar ended': lambda: after_a_move(80, self.shot(99, other_board()), ('unknown', 'ended')),
            'the HP bar is full before and after': lambda: after_a_move(100, self.shot(100, other_board()), ('same', 'unknown')),
            'the wave changed': lambda: after_a_move(80, frame(other_board(), bars='one_a100', art=200), ('changed', 'ended')),
            'a bar that cannot be read after the move': lambda: after_a_move(80, frame(other_board(), bars=None), ('unknown', 'unknown')),
            'the board did not change': lambda: after_a_move(80, self.shot(60), ('same', 'same')),
            'wave_not_same at the confirm': lambda: self.assertEqual(self.app.confirm(self.app.plan(self.shot(60))['plan'], lambda: self.shot(75))['refused']['code'], 'wave_not_same'),
            'a bar that cannot be read at the plan': lambda: self.assertEqual(self.app.plan(*(frame(bars=None) for _ in range(3)))['refused']['code'], 'enemy_bar_unreadable'),
            'another board at the confirm': lambda: self.assertEqual(self.app.confirm(self.app.plan(self.shot())['plan'], lambda: self.shot(80, other_board()))['refused']['code'], 'board_changed'),
            'a result that the client did not get': lambda: self.assertEqual(self.app.result('0' * 16, self.shot())['refused']['code'], 'plan_gone'),
        }
        for name, sign in cases.items():
            with self.subTest(name):
                self.auto()
                sign()
                self.assertIsNone(self.session.icon)
                self.assertIn('icon_read `unknown` is dropped: ', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))
                self.assertEqual(self.then(self.shot(60, other_board()) if 'did not change' in name else None), 'dropped')

    def test_the_text_of_the_screen_after_a_move_drops_the_word(self):
        self.auto()
        plan = self.go(self.shot(), self.shot())
        type(self).screen = dict(hp=(300, 1000))
        self.assertTrue(self.after(plan, self.shot(60, other_board()))['auto']['may_continue'])
        self.assertEqual(self.app.plan(self.shot(60, other_board()))['refused']['code'], 'auto_stopped')   # the reading beside the next plan: the team HP is low
        type(self).screen = {}
        self.assertEqual(self.then(self.shot(60, other_board())), 'dropped')
        self.app.start()   # preview has no stop: the reading beside the next plan is a warning, and it takes the word away all the same
        self.app.post('session/wave', dict(step='same', icon_read='unknown'))
        plan = self.go(self.shot(), self.shot())
        type(self).screen = dict(hp=(300, 1000))
        answer = self.after(plan, self.shot(60, other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], self.session.icon), ('same', 'same', 'unknown'), answer)
        warned = self.app.plan(frame=answer['frame_ids'][-1])
        self.assertTrue(any('below 35 percent' in text for text in warned['warnings']), warned)
        self.assertIsNone(self.session.icon)
        type(self).screen = {}
        self.assertEqual(self.app.plan(self.shot(60, other_board()))['icon']['code'], 'icon_unnamed')

    def test_the_steps_that_drop_the_word(self):
        for name, step in (('next', dict(step='next')), ('other flags', dict(flags={'--first-combos': '3+'})), ('the empty text', dict(icon_read=''))):
            with self.subTest(name):
                self.auto()
                self.assertEqual(self.then(**step), 'dropped')
        self.auto()
        self.app.start(mode='auto-wave')   # a new session
        self.assertEqual(self.then(), 'dropped')
        self.auto()   # a request that is not valid
        with self.assertRaisesRegex(ValueError, '^400 '):
            self.app.post('session/wave', dict(step='sideways'))
        self.assertEqual(self.then(), 'dropped')
        self.auto()   # a word for another label is no word for this icon, and the question takes it away
        self.app.post('session/wave', dict(step='same', mode='preview'))
        self.assertEqual(self.app.plan(raw(with_icon(filled(80), 'combo5')))['icon']['code'], 'icon_uncovered')
        self.assertEqual(self.then(), 'dropped')

    def test_a_read_is_a_new_word(self):
        """The arena: the read step answers for an icon that the PC cannot name, and it takes an older word away (the user read another text)."""
        shot = lambda: raw(filled(80, arena=True))   # noqa: E731
        self.app.start(mode='auto-wave')
        self.app.post('session/wave', dict(step='same', icon_read='unknown'))
        self.app.read(shot())
        self.assertEqual((self.session.icon, self.session.read), (None, True))
        self.assertIn('plan', self.app.plan(shot()))
        self.assertEqual(self.app.post('session/wave', dict(step='next'))['auto']['may_continue'], True)
        self.assertFalse(self.session.read)


class EnemyRead(Http):
    """Work order 159 (issue #141): the switch Enemy read, `enemy_read` of a session start. OFF: the icon of the enemy is never a reason to refuse or to ask. Every other refusal, stop and sign is as
    with ON: `both` plays a scene two times, call for call, with ON (each wave step says the word about the icon of the fixture, so that the icon is never the question) and with OFF (no step says a
    word), and every answer of the two must be the same."""
    ICONS = (('unknown', (None, None), 'icon_unnamed'), ('combo_floor:5', ('combo5', None), 'icon_uncovered'), ('time_cut+combo_floor:6@side', ('hourglass', 'side_com6'), 'icon_stops'))

    def shot(self, name=None, side=None, arena=False):
        picture = filled(80, arena=arena)
        return raw(with_icon(picture, name, side) if name else picture)

    def both(self, scene, mode='auto-wave', flags=None):
        """SCENE(step) in MODE with Enemy read ON and with OFF; `step` makes a wave step of the user. Returns the codes of the refusals, in their order."""
        runs, real = [], type(self.app).post
        for off in (False, True):
            type(self).screen, rows = {}, []

            def post(name, body, frames=(), rows=rows):
                rows.append((name, real(self.app, name, body, frames)))
                return rows[-1][1]

            def step(what='same', off=off, **more):
                return self.app.post('session/wave', dict(step=what, **({} if off else dict(icon_read='unknown')), **more))
            self.app.post = post
            self.app.start(mode=mode, flags=flags or {}, **(dict(enemy_read=False) if off else {}))
            step()
            scene(step)
            runs.append(rows)
        del self.app.post
        self.assertEqual([name for name, _ in runs[0]], [name for name, _ in runs[1]])
        self.assertEqual(replay_client.differences(runs[0][0][1], runs[1][0][1]), [('new', 'enemy_read', None, False)])   # the start says OFF back, and nothing else
        for n, ((name, on), (_, off)) in enumerate(zip(runs[0][1:], runs[1][1:]), 1):
            self.assertEqual(replay_client.differences(on, off), [], (n, name))
        return [answer['refused']['code'] for _, answer in runs[1] if 'refused' in answer]

    def test_the_field_of_the_session_start(self):
        """ON for each client that does not say it, and for `true`: nothing in the answers says a switch. OFF only for `false`. No other value, no other call, and no other session has it."""
        for fields in ({}, dict(enemy_read=True)):
            started = self.app.post('session/start', dict(mode='auto-wave', **fields))
            self.assertNotIn('enemy_read', started)
            self.app.session = started['session']
            self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'enemy_rule', fields)
            self.assertNotIn('enemy_read', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))
        for wrong in ('false', 'off', 0, 1, None, [], {}):
            with self.assertRaisesRegex(ValueError, '^400 .*enemy_read: true or false', msg=repr(wrong)):
                self.app.post('session/start', dict(mode='preview', enemy_read=wrong))
        started = self.app.post('session/start', dict(mode='auto-wave', enemy_read=False))
        self.assertIs(started['enemy_read'], False)
        self.app.session = started['session']
        self.assertIn('| session start | mode=auto-wave speed=full team=- arena=False enemy_read=off stage=""', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))
        self.assertEqual({call for call, names in server.FIELDS.items() if 'enemy_read' in names}, {'session/start'})
        with self.assertRaisesRegex(ValueError, '^400 .*unknown field: enemy_read'):
            self.app.post('session/wave', dict(step='same', enemy_read=True))
        with self.assertRaisesRegex(ValueError, '^400 .*unknown field: enemy_read'):
            self.app.plan(self.shot(), wave_step=dict(step='same', enemy_read=False))
        self.app.start(mode='auto-wave')   # the next session says nothing: ON again
        self.assertEqual(self.app.plan(self.shot())['refused']['code'], 'enemy_rule')

    def test_off_the_icon_is_never_a_question(self):
        """An icon that the PC cannot name, one with a rule that the wave does not have, one for which the tools always stop: with OFF a plan and its GO in both modes, no warning, and nothing open
        (`icon.code`). What the PC read stays in the answer. With ON the same pictures get the warning and the refusal of before."""
        for label, look, code in self.ICONS:
            for mode in MODES:
                with self.subTest((label, mode)):
                    self.app.start(mode=mode)
                    on = self.app.plan(self.shot(*look))
                    if mode == 'auto-wave':
                        self.assertEqual((on['refused']['code'], on['refused']['icon']['code'], on['auto']['may_continue']), ('enemy_rule', code, False), on)
                    else:
                        self.assertEqual((on['icon']['code'], len(on['warnings'])), (code, 1), on)
                    self.app.start(mode=mode, enemy_read=False)
                    off = self.app.plan(self.shot(*look))
                    self.assertIn('plan', off, off)
                    read = (on.get('refused') or on)['icon']
                    self.assertEqual((off['icon'], off['enemy_icon'], off['warnings']), (dict(read, code=None, phone=None), label, []), off)
                    self.assertEqual((off['auto'] or {}).get('may_continue'), True if mode == 'auto-wave' else None)
                    self.assertTrue(self.app.confirm(off['plan'], lambda: self.shot(*look))['go'])   # noqa: B023
                    self.assertEqual(self.app.result(off['plan'], None, touch='not_sent')['settled'], True)

    def test_off_the_rules_of_the_owner_are_the_rules_of_the_wave(self):
        """OFF asks nothing about the icon, and it takes nothing from the icon: the plan has the rules that the owner set (another floor than the one of the icon), and none after the next wave."""
        self.app.start(mode='auto-wave', enemy_read=False)
        self.assertEqual(self.app.rules({'--keep': 'h,first'})['flags'], {'--keep': 'h,first'})   # (work order 170: the row `Never clear` with `1st only`; it is --first-wave-no for the solver)
        plan = self.app.plan(self.shot('combo5'), wave_step=dict(step='same'))
        wave = {r['rule']: r['value'] for r in plan['rules'] if r['source'] == 'the user, this wave'}
        self.assertEqual((wave, plan['rules_now'], plan['auto']['may_continue']), ({'--first-wave-no': 'h'}, dict(line=options.line({'--keep': 'h,first'}), open=False), True), plan)
        self.assertNotIn('--total-combos', [r['rule'] for r in plan['rules']])
        self.assertEqual(self.app.post('session/wave', dict(step='next'))['flags'], {})
        self.assertEqual(self.app.plan(self.shot('combo5'))['rules_now'], dict(line='plain', open=False))

    def test_off_the_steps_after_a_move_are_as_with_on(self):
        """The fence of the wave: a bar that ended, a frame that shows nothing sure, a wave that changed. No plan in either mode before the step of the user."""
        ended, later, new = (lambda: raw(filled(100), other_board())), (lambda: raw(filled(100), other_board(2))), (lambda: frame(other_board(3), bars='one_a100', art=200))

        def scene(step):
            self.assertEqual(self.judged(self.go(raw(filled(80)), raw(filled(80))), ended())['sub_wave'], 'ended')
            self.app.plan(ended())
            self.app.plan(ended())   # nothing counts down
            step()
            plan = self.go(ended(), ended())
            type(self).screen = dict(dialog=['ok'])
            self.judged(plan, later())
            type(self).screen = {}
            self.app.plan(later())
            step()
            self.assertEqual(self.judged(self.go(later(), later()), new())['wave'], 'changed')
            self.app.plan(new())
            step('next')
            self.go(new(), new())
        for mode in MODES:
            with self.subTest(mode):
                self.assertEqual(self.both(scene, mode), ['hp_bar_ended', 'hp_bar_ended', 'wave_unsure', 'wave_step'])

    def test_off_the_rules_are_to_check_after_a_sign_as_with_on(self):
        ended, rule = (lambda: raw(filled(99), other_board())), {'--total-combos': '5+'}

        def scene(step):
            self.judged(self.go(raw(filled(80)), raw(filled(80))), ended())
            self.app.plan(ended())
            step()                       # `it is still this wave` is no look at the rules
            answer = self.app.plan(ended())
            self.assertEqual((answer['refused']['code'], answer['rules_now']), ('rules_check', dict(line='total 5+', open=True)), answer)
            self.app.rules(rule)         # the user looked: the same rules
            self.app.plan(ended())
            step()
            self.go(ended(), ended())
        self.assertEqual(self.both(scene, flags=rule), ['hp_bar_ended', 'rules_check', 'auto_stopped'])

    def test_off_every_reason_of_the_tools_is_as_with_on(self):
        """Each reason that a tool can give for a stop before the search or at the gate of the planning frame (phone_texts.TOOLS, and the texts that core.TEXTS knows): the same refusal."""
        texts = [f'{name}: the words of the tool at 2,3.' for name in phone_texts.TOOLS]
        texts += ['Capture age 3.2 s', 'Live attempt expired', 'read_defender: the first wave', 'plan_handoff:shield_decision: shielded runes at 4,1 5,3 3,4.', 'without a user answer', 'ABORT=unknown-or-special',
                  'ABORT=puzzle_outline', 'Board comparison refused', 'NOT_FOUND', 'solver_timeout', 'Phone is not awake', 'plan_handoff:sticky_look_unnamed: run again with --sticky.']

        def scene(step):
            for text in texts:
                with patch.object(self.bridge.seam, 'plan', side_effect=turn.Stop(text)):
                    self.app.plan(raw(filled(80)))
                step()
        self.assertEqual(self.both(scene), [core.named(text).code for text in texts])

    def test_off_every_look_at_the_board_and_at_the_bars_is_as_with_on(self):
        """The real readers and the real gate: a rune that is not known, another board, a bar that rose, a hidden bar, an empty bar, a phone that is not awake, a move without damage, a low team HP."""
        special = PLAIN.copy()
        special[90:180, 180:270] = np.random.default_rng(3).integers(0, 255, (90, 90, 3), np.uint8)

        def scene(step):
            self.app.plan(raw(filled(80), special))
            step()
            self.app.confirm(self.app.plan(raw(filled(80)))['plan'], lambda: raw(filled(80), other_board()))
            step()
            self.app.confirm(self.app.plan(raw(filled(60)))['plan'], lambda: raw(filled(80)))
            step()
            self.assertEqual(self.app.plan(frame(bars=None))['need']['code'], 'bar_hidden')
            self.app.plan(*(frame(bars=None) for _ in range(3)))
            step()
            self.app.plan(raw(filled(0)))
            step()
            self.app.plan(raw(filled(80)), device=dict(replay_client.DEVICE, awake=False))
            step()
            answer = self.judged(self.go(raw(filled(100)), raw(filled(100))), raw(filled(100), other_board()))
            self.assertEqual(answer['auto']['code'], 'no_damage', answer)
            self.app.plan(raw(filled(100), other_board()))
            step()
            plan = self.go(raw(filled(80)), raw(filled(80)))
            type(self).screen = dict(hp=(300, 1000))
            self.app.plan(frame=self.judged(plan, raw(filled(60), other_board()))['frame_ids'][-1])
        self.assertEqual(self.both(scene), ['unknown_rune', 'board_changed', 'wave_not_same', 'enemy_bar_unreadable', 'last_hit', 'phone_state', 'auto_stopped', 'auto_stopped'])

    def test_off_the_stops_between_two_turns_are_as_with_on(self):
        """Review 159, L1 (its mutations R5, R7, R10 and R11): another enemy on the next planning frame of a running auto, a hard hit in the text beside that plan, a sign that comes between the plan and its GO, and
        a move that took too long."""
        rule, after = {'--total-combos': '5+'}, (lambda n=1: raw(filled(60), other_board(n)))

        def another(step):
            self.assertTrue(self.judged(self.go(raw(filled(80)), raw(filled(80))), after())['auto']['may_continue'])
            self.app.plan(frame(other_board(2), bars='one_a100', art=200))

        def hard_hit(step):
            self.judged(self.go(raw(filled(80)), raw(filled(80))), after())
            plan = self.go(after(), after())   # the text beside this plan has the HP of the team after the first move
            type(self).screen = dict(hp=(450, 1000))
            answer = self.app.plan(frame=self.judged(plan, raw(filled(40), other_board(2)))['frame_ids'][-1])
            self.assertIn('the last hit took more than', answer['refused']['text'])

        def sign(step):
            plan = self.app.plan(raw(filled(80)))['plan']
            with self.assertRaisesRegex(ValueError, '^400 '):
                self.app.post('session/wave', dict(step='same', nonsense=1))
            self.app.confirm(plan, lambda: raw(filled(80)))

        def too_long(step):
            plan = self.go(raw(filled(80)), raw(filled(80)))
            self.app.touch_ms = 9000
            self.assertEqual(self.judged(plan, after())['auto']['code'], 'time_wrong')
            self.app.plan(after())
        for scene, flags, codes in ((another, None, ['wave_not_same']), (hard_hit, None, ['auto_stopped']), (sign, rule, ['rules_check']), (too_long, None, ['auto_stopped'])):
            with self.subTest(scene.__name__):
                self.assertEqual(self.both(scene, flags=flags), codes)

    def test_off_the_read_of_the_arena_is_as_with_on(self):
        """The read of the defender is a rule of the tools: OFF does not cover it. The first wave, a step without a read, a name without a frame, an open dialog, and the wave after a change."""
        shot, new = (lambda: raw(filled(80, arena=True))), (lambda: frame(other_board(), bars='one_a100', art=200, arena=True))

        def scene(step):
            self.app.plan(shot())
            step()
            self.app.plan(shot())
            self.app.post('session/wave', dict(step='same', defender='unlisted'))
            type(self).screen = dict(dialog=['ok'])
            self.app.read(shot())
            type(self).screen = {}
            self.assertIn('read', self.app.read(shot()))
            self.assertTrue(self.judged(self.go(shot(), shot()), new())['read_defender'])
            self.app.plan(new())
            step('next')
            self.app.plan(new())
            self.app.read(new())
            self.go(new(), new())
        for mode in MODES:
            with self.subTest(mode):
                self.assertEqual(self.both(scene, mode), ['read_defender', 'read_defender', 'read_not_recorded', 'read_not_recorded', 'wave_step', 'read_defender'])

    def test_off_after_the_read_of_the_arena_the_icon_is_no_question(self):
        """The icon has a rule. With OFF the refusal `read_defender` and the answer of the read say what the PC read and the same choices, and that nothing is open about the icon; after `unlisted`
        auto-wave plays the wave. A read that NAMES an entry of the defender list is as with ON: the name is the word of the user about a rule, and the wave must hold it."""
        shot = lambda: self.shot('combo5', arena=True)   # noqa: E731
        for off in (False, True):
            self.app.start(mode='auto-wave', **(dict(enemy_read=False) if off else {}))
            asked = self.app.plan(shot())['refused']
            read = self.app.read(shot())
            code = None if off else 'icon_uncovered'
            for icon, choices in ((asked['icon'], asked['choices']), (read['icon'], read['choices'])):
                self.assertEqual((icon['label'], icon['flags'], icon['code'], icon['phone']), ('combo_floor:5', {'--total-combos': '5+'}, code, phone_texts.ICONS.get(code)))
                self.assertEqual([c['defender'] for c in choices], ['combo-side-mark', 'combo-shield-8'])
            self.assertEqual((asked['code'], read['read']['defender'], read['read']['icon']), ('read_defender', 'unlisted', 'combo_floor:5'))
            answer = self.app.plan(shot())
            if off:
                self.assertEqual((answer['auto']['may_continue'], answer['warnings'], answer['icon']['code']), (True, [], None), answer)
                self.assertTrue(self.app.confirm(answer['plan'], shot)['go'])
            else:
                self.assertEqual((answer['refused']['code'], answer['refused']['icon']['code']), ('enemy_rule', 'icon_uncovered'), answer)
            self.app.start(mode='auto-wave', **(dict(enemy_read=False) if off else {}))
            self.assertEqual(self.app.read(shot(), defender='combo-side-mark')['icon']['code'], 'icon_uncovered')
            refused = self.app.plan(shot())['refused']
            self.assertEqual((refused['code'], refused['icon']['code']), ('enemy_rule', 'icon_uncovered'), refused)
            self.assertIn('the defender `combo-side-mark` of the list was named', refused['text'])
            self.assertIsNone(self.app.read(shot(), defender='combo-side-mark', flags={'--total-combos': '5+'})['icon']['code'])
            self.assertTrue(self.app.plan(shot())['auto']['may_continue'])


class EndedBar(Http):
    """Work order 138, point 11 (the first live session of the app, 2026-12-25): after an HP bar that ended the picture never decides alone. The next enemy of a stage stood there with a full bar,
    the rule read `the same bars and the same picture`, and preview offered the next plan with Go. Now: `wave` is `unknown`, and no plan before the user has said `same` or `next`."""

    def ended(self, mode, before=80, after=None):
        self.auto() if mode == 'auto-wave' else self.app.start()
        plan = self.go(raw(filled(before)), raw(filled(before)))
        return self.judged(plan, after or raw(filled(99), other_board()))

    def refused(self, answer):
        refused = answer['refused']
        self.assertEqual((refused['code'], refused['phone'], refused['again'], refused['cells']), ('hp_bar_ended', phone_texts.LATER['hp_bar_ended'], 'look', []), refused)
        self.assertNotIn('search', answer)
        return refused

    def test_no_plan_in_preview_before_the_word_of_the_user(self):
        answer = self.ended('preview')
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['settled'], answer['auto']), ('unknown', 'ended', True, None), answer)
        self.assertEqual(answer['signal'], 'wave_changed=no bar_changed=yes sub_wave=ended wave_seen=1')   # the signal of the tools is theirs
        self.assertIn('the same enemy with its next bar, or a new enemy', answer['why'][0])
        self.assertIn('an enemy HP bar is full again', answer['why'][1])
        self.assertEqual(self.session.kept, {})
        for _ in range(2):   # the same answer each time: nothing counts down and nothing opens by itself
            self.refused(self.app.plan(raw(filled(99), other_board())))
        self.assertEqual(self.app.plan(frame=answer['frame_ids'][-1])['refused']['code'], 'frame_gone')
        self.assertIsNone(self.session.plan)
        plan = self.app.plan(raw(filled(99), other_board()), wave_step=dict(step='same'))   # the user looked: the same enemy with its next bar
        self.assertIn('plan', plan, plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: raw(filled(99), other_board()))['go'])

    def test_the_next_wave_is_the_other_word(self):
        self.ended('preview')
        self.refused(self.app.plan(raw(filled(99), other_board())))
        self.assertEqual(self.app.post('session/wave', dict(step='next'))['wave'], 2)
        self.assertIn('plan', self.app.plan(raw(filled(99), other_board())))

    def test_auto_wave_gets_the_same_refusal(self):
        answer = self.ended('auto-wave')
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']['may_continue'], answer['auto']['code']), ('unknown', 'ended', False, 'bar_ended'), answer)
        self.refused(self.app.plan(raw(filled(99), other_board())))
        self.assertEqual(self.app.plan(raw(filled(99), other_board()), wave_step=dict(step='same'))['refused']['code'], 'enemy_rule')   # and the word about the icon is gone with the bar
        self.assertIn('plan', self.app.plan(raw(filled(99), other_board()), wave_step=dict(step='same', icon_read='unknown')))

    def test_every_way_in_which_a_bar_ends(self):
        for name, before, after, why in (('the upper bar of two is gone', 'two_a11', 'one_a100', 'the upper bar of a two-bar enemy is gone'), ('one enemy less', 'alone_pair', 'alone_25', 'one enemy HP bar less')):
            with self.subTest(name):
                self.app.start()
                plan = self.go(frame(bars=before), frame(bars=before))
                answer = self.judged(plan, frame(other_board(), bars=after))
                self.assertEqual((answer['wave'], answer['sub_wave']), ('unknown', 'ended'), answer)
                self.assertIn(why, answer['why'][1])
                self.refused(self.app.plan(frame(other_board(), bars=after)))

    def test_a_frame_after_a_move_without_a_result(self):
        """Preview, an app that sends no result: the next planning frame is the frame after the move, and the same rule holds for it."""
        self.app.start()
        self.go(raw(filled(80)), raw(filled(80)))
        self.refused(self.app.plan(raw(filled(99), other_board())))
        self.refused(self.app.plan(raw(filled(99), other_board())))
        self.assertIn('plan', self.app.plan(raw(filled(99), other_board()), wave_step=dict(step='same')))

    def test_a_clear_change_and_a_lower_bar_are_as_before(self):
        self.app.start()
        plan = self.go(raw(filled(80)), raw(filled(80)))
        answer = self.judged(plan, frame(other_board(), bars='one_a100', art=200))   # another picture and a full bar: the wave changed
        self.assertEqual((answer['wave'], answer['sub_wave']), ('changed', 'ended'), answer)
        self.assertEqual(self.app.plan(frame(other_board(), bars='one_a100', art=200))['refused']['code'], 'wave_step')
        self.app.start()
        plan = self.go(raw(filled(80)), raw(filled(80)))
        answer = self.judged(plan, raw(filled(60), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave']), ('same', 'same'), answer)
        self.assertIn('plan', self.app.plan(frame=answer['frame_ids'][-1]))


class NotSeen(Http):
    """Review 138, M1: the fence of point 11 had a hole. When the frame after a move was no battle screen (the banner of the next battle, a dialog, the result screen, a team HP that cannot be
    read), the answer of the pictures was thrown away: `unknown`, `unknown`, no `need_step`, and preview gave the next plan and its GO, also when a bar had ended behind that screen. Now every
    frame after a move on which the service did not read `the same wave` holds the next plan in both modes until the wave step of the user, with the code `wave_unsure` and a text that names
    the two keys. `wave` in the answer of `result` is `same` exactly when no step is needed (the app of work order 137 asks `Still wave N?` at every other answer)."""
    # (work order 157: the result screen has its own answer now, `battle_over`, and its own refusal of the next plan: test_battle_over.py)
    SCREENS = (('the banner of the next battle', dict(transition=True)), ('a dialog', dict(dialog=['ok'])), ('a team HP that cannot be read', dict(hp=None)))

    def refused(self, answer):
        refused = answer['refused']
        self.assertEqual((refused['code'], refused['phone'], refused['again'], refused['cells']), ('wave_unsure', phone_texts.LATER['wave_unsure'], 'look', []), refused)
        self.assertNotIn('search', answer)
        self.assertIsNone(self.session.plan)
        return refused

    def held(self, mode, after, expect, why, first=None, screen=None):
        """A move in MODE from the frame FIRST, the frame AFTER it (the text reader says SCREEN): the answer EXPECT; no plan before the wave step, whatever is asked; then the step opens it."""
        type(self).screen = {}
        self.auto(first and first()) if mode == 'auto-wave' else self.app.start()
        first = first or (lambda: raw(filled(80)))
        plan = self.go(first(), first())
        type(self).screen = screen or {}
        answer = self.judged(plan, after())
        type(self).screen = {}
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['settled']), (*expect, True), answer)
        self.assertEqual((self.session.need_step.code, self.session.kept), ('wave_unsure', {}))
        self.assertIn(why, str(self.session.need_step))
        if mode == 'auto-wave':
            self.assertFalse(answer['auto']['may_continue'], answer)
        for _ in range(2):   # the same answer each time: the refusal opens nothing, and nothing counts down
            self.assertIn(why, self.refused(self.app.plan(after()))['text'])
        self.refused(self.app.plan(*(after() for _ in range(3))))
        self.assertEqual(self.app.plan(frame=answer['frame_ids'][-1])['refused']['code'], 'frame_gone')
        self.assertEqual(self.app.post('ticket', dict(plan=plan))['refused']['code'], 'plan_gone')
        self.refused(self.app.plan(after()))
        return answer

    def test_a_bar_that_ended_behind_a_screen_that_is_no_battle_screen(self):
        """The fixture of the review: a move from 80 percent, then a full bar and the same picture. On a battle screen that is `hp_bar_ended` (EndedBar); behind each of these screens the
        first version gave the next plan and a GO in preview."""
        after = lambda: raw(filled(99), other_board())   # noqa: E731
        for mode in MODES:
            for name, screen in self.SCREENS:
                with self.subTest((mode, name)):
                    answer = self.held(mode, after, ('unknown', 'unknown'), 'the screen is no battle screen', screen=screen)
                    self.assertNotEqual(answer['screen'], 'battle')
                    step = dict(step='same', **({'icon_read': 'unknown'} if mode == 'auto-wave' else {}))   # the user looked: the same enemy
                    plan = self.app.plan(after(), wave_step=step)
                    self.assertIn('plan', plan, plan)
                    self.assertTrue(self.app.confirm(plan['plan'], after)['go'])

    def test_a_clear_change_behind_such_a_screen_is_held_too(self):
        """Recorded (gods-night/b m40 and m80, arena-task/run7 t7): a real wave change whose frame after the move was no battle screen. The pictures are not believed there, so it is not
        `wave_step`; the text names both keys, and the step `next` is the other word."""
        after = lambda: frame(other_board(), bars='one_a100', art=200)   # noqa: E731
        for mode in MODES:
            with self.subTest(mode):
                self.held(mode, after, ('unknown', 'unknown'), 'the screen is no battle screen: dialog', screen=dict(dialog=['ok']))
                self.assertEqual(self.app.post('session/wave', dict(step='next', **({'icon_read': 'unknown'} if mode == 'auto-wave' else {})))['wave'], 2)
                self.assertIn('plan', self.app.plan(after()))

    def test_a_bar_that_cannot_be_read(self):
        """No bar after the move: the rule says `unsure`. A bar that reads `?` before and after with the same picture (three bars: the service reads the upper one as `?`): the rule of a stage
        says `the same wave`, the service cannot see a bar end, and the answer is `unknown` now (before: `same`, and the next plan in preview)."""
        three = lambda board=PLAIN: raw(three_bars(), board)   # noqa: E731
        self.assertFalse(rules.readable(rules.bars(three_bars())))
        self.assertEqual((wave_look.judge_frames(three_bars(), drag.raw_frame(three(other_board()))).changed, wave_look.judge_frames(three_bars(), drag.raw_frame(three(other_board()))).sub_wave), ('no', 'unknown'))
        for mode in MODES:
            with self.subTest(mode):
                answer = self.held(mode, lambda: frame(other_board(), bars=None), ('unknown', 'unknown'), 'an enemy HP bar is not readable after the move')
                self.assertEqual(answer.get('screen'), 'battle')
        answer = self.held('preview', lambda: three(other_board()), ('unknown', 'unknown'), 'an enemy HP bar cannot be read before the move', first=three)
        self.assertIn('the service cannot see if a bar ended', answer['why'][0])
        self.assertIn('plan', self.app.plan(three(other_board()), wave_step=dict(step='same')))
        veiled = filled(80).copy()   # issue #137, R2-L2: a sign over the end of the fill, BEFORE the move only
        veiled[438:460, 270:413] = (205, 190, 255)
        self.assertEqual([rules.readable(rules.bars(picture)) for picture in (veiled, filled(60))], [False, True])
        self.held('preview', lambda: raw(filled(60), other_board()), ('unknown', 'unknown'), 'an enemy HP bar cannot be read before the move', first=lambda: raw(veiled))

    def test_a_picture_between_the_limits(self):
        """(Work order 167: with a bar that did not fall. A lower bar is the bar of the same enemy: test_same_enemy.py.)"""
        for mode in MODES:
            with self.subTest(mode):
                moved = drag.raw_frame(raw(filled(80), other_board())).copy()
                moved[150:212] = 230   # 3 of the 14 rows of the enemy picture
                self.assertEqual(wave_change.judge_frames(filled(80), moved).code, 'between')
                pictures = itertools.count(1)
                answer = self.held(mode, lambda: again(raw(moved), next(pictures)), ('unknown', 'same'), 'between the idle limit')
                self.assertEqual(answer.get('screen'), 'battle')

    def test_a_frame_after_a_move_without_a_result(self):
        """Preview, an app that sends no result: the next planning frame is the frame after the move, and the same rule holds for it (before: a plan with a warning)."""
        for name, after, why in (('no bar', lambda: frame(other_board(), bars=None), 'not readable after the move'), ('a picture between the limits', None, 'between the idle limit')):
            with self.subTest(name):
                if after is None:
                    moved = drag.raw_frame(raw(filled(60), other_board())).copy()
                    moved[150:212] = 230
                    pictures = itertools.count(1)
                    after = lambda: again(raw(moved), next(pictures))   # noqa: E731
                self.app.start()
                self.go(raw(filled(80)), raw(filled(80)))
                for _ in range(2):
                    self.assertIn(why, self.refused(self.app.plan(after()))['text'])
                self.assertIn('plan', self.app.plan(after(), wave_step=dict(step='same')))
        self.app.start()   # issue #137, R2-L2: the same picture, and a bar that cannot be read: nobody can see if it ended
        self.go(raw(three_bars()), raw(three_bars()))
        for _ in range(2):
            self.assertIn('(wave no: the same bars and the same picture; HP bar unknown', self.refused(self.app.plan(raw(three_bars(), other_board())))['text'])

    def test_a_frame_that_reads_the_same_wave_needs_no_step(self):
        """As before: the same wave with readable bars. A lower bar goes on by the frame ID; a bar that is full before and after is `unknown` for the HP bars and stops auto-wave, and preview
        plans on (the pictures show the bars, and the rule reads the same wave)."""
        self.app.start()
        plan = self.go(raw(filled(80)), raw(filled(80)))
        answer = self.judged(plan, raw(filled(60), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], self.session.need_step), ('same', 'same', None), answer)
        self.assertIn('plan', self.app.plan(frame=answer['frame_ids'][-1]))
        self.app.start()
        plan = self.go(raw(filled(100)), raw(filled(100)))
        answer = self.judged(plan, raw(filled(100), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], self.session.need_step), ('same', 'unknown', None), answer)
        self.assertIn('plan', self.app.plan(raw(filled(100), other_board())))
        self.app.start()   # the text beside the next plan (the pictures said `same`): a warning in preview, as before
        plan = self.go(raw(filled(80)), raw(filled(80)))
        type(self).screen = dict(dialog=['ok'])
        answer = self.judged(plan, raw(filled(60), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], self.session.need_step), ('same', 'same', None), answer)
        warned = self.app.plan(frame=answer['frame_ids'][-1])
        self.assertTrue(any('no battle screen' in text for text in warned['warnings']), warned)

    def test_the_arena_asks_for_the_read_as_before(self):
        """In the arena the tools ask for the read of the defender after such a frame; their question comes, and the read step is the wave step that opens both."""
        shot = lambda percent=80, board=PLAIN: raw(filled(percent, arena=True), board)   # noqa: E731
        self.app.start()
        self.app.read(shot())
        plan = self.go(shot(), shot())
        type(self).screen = dict(dialog=['ok'])
        answer = self.judged(plan, shot(60, other_board()))
        type(self).screen = {}
        self.assertEqual((answer['wave'], answer['read_defender'], self.session.need_step.code), ('unknown', True, 'wave_unsure'), answer)
        self.assertEqual(self.app.plan(shot(60, other_board()))['refused']['code'], 'read_defender')
        self.app.read(shot(60, other_board()))
        self.assertIn('plan', self.app.plan(shot(60, other_board())))


class StillFull(Http):
    """Review 138 round 2 (R2-M1), a TEXT only (the decision of the commander; the fence is the owner's choice). A kill in ONE move from a full bar, with a next enemy whose bar is at the same
    place and whose picture is small, reads `wave: same`, `sub_wave: unknown`, as a move without damage does. Preview then gives the next path and its GO, and nobody asked. Now the first
    preview plan after such a move has one more line, the LAST of `warnings`, `why` of the result names the new enemy, and the stop of auto-wave names both readings and both keys. Nothing
    that is played or asked changes: the plan and its GO come as before."""
    ICON = 'the enemy icon reads `unknown` and the flags of this wave do not cover it: read the enemy text and set the flags'
    LINE = 'The enemy HP bar is still full: no damage, or a NEW enemy. A new enemy: tap Next wave.'

    def shot(self, percent=100, board=None, name=None):
        picture = filled(percent)
        return raw(with_icon(picture, name) if name else picture, board)

    def moved(self, before=100, after=100, name=None, **start):
        """A preview move from a bar at BEFORE, and the judged frame after it with the bar at AFTER (the same picture, another board)."""
        self.app.start(**start)
        plan = self.go(self.shot(before, name=name), self.shot(before, name=name))
        return self.judged(plan, self.shot(after, other_board(), name))

    def test_the_first_preview_plan_after_the_move_says_both_readings(self):
        answer = self.moved()
        self.assertEqual((answer['wave'], answer['sub_wave'], self.session.need_step), ('same', 'unknown', None), answer)
        plan = self.app.plan(self.shot(100, other_board()))   # no wave step is asked, as before: the path comes, with the line
        self.assertEqual(plan['warnings'], [self.ICON, self.LINE], plan)   # the LAST line; the sentence about the icon keeps its place
        self.assertEqual(phone_texts.STILL_FULL, self.LINE)
        self.assertIn('no damage, or the next bar, or a NEW enemy with a full bar', answer['why'][1])
        self.assertTrue(self.app.confirm(plan['plan'], lambda: self.shot(100, other_board()))['go'])   # a text only: the GO is the one of before
        self.app.start()   # one time: the second plan of the same board does not repeat it
        plan = self.go(self.shot(), self.shot())
        self.judged(plan, self.shot(100, other_board()))
        first = self.app.plan(self.shot(100, other_board()))
        second = self.app.plan(self.shot(100, other_board()))
        self.assertEqual((first['warnings'][-1], second['warnings']), (self.LINE, [self.ICON]), second)

    def test_the_bar_of_the_planning_picture_is_lower(self):
        """Issue #137, R3-L1: he played by hand after that move, so the bar is not full any more. The line said `is still full`. It stays, because a NEW enemy can stand there too, and its words are true."""
        was, moved = phone_texts.WAS_FULL, (lambda percent: self.shot(percent, other_board()))
        self.moved()
        self.assertEqual(self.app.plan(moved(60), wave_step=dict(step='same'))['warnings'], [self.ICON, was])
        self.assertEqual(self.app.plan(moved(60))['warnings'], [self.ICON])   # one time
        self.moved()
        plan = self.app.plan(raw(three_bars(), other_board()), wave_step=dict(step='same'))   # a bar that nobody can read is not surely lower
        self.assertEqual(plan['warnings'][-1], self.LINE)
        self.assertLessEqual(len(was), 90)
        self.assertRegex(was, r'^The HP bar was full after the last move: no damage, or a NEW enemy\. New: tap Next wave\.$')

    def test_it_is_the_only_new_line(self):
        """With rules that leave no other sentence (the icon is covered by the flags of the wave) only the sentence about the rules stands beside the line; a plan that is refused first does not use it up. When he has
        said the rules again, the line stands alone: `warnings[0]` with `open` false (issue #138, L7), and a client that drops the sentence about the rules by its place must not drop this one."""
        flags = {'--total-combos': '5+'}
        answer = self.moved(name='combo5', flags=flags)
        self.assertEqual((answer['wave'], answer['sub_wave']), ('same', 'unknown'), answer)
        self.assertEqual(self.app.plan(frame='f999')['refused']['code'], 'frame_gone')   # a refused plan
        plan = self.app.plan(self.shot(100, other_board(), 'combo5'))
        # (the merge into work order 154: this wave has a rule about the enemy, and the move was a sign, so the sentence about the rules that are to check is `warnings[0]`; the line stays the last one)
        check = 'rules to check (total 5+): the enemy may have changed'
        self.assertEqual((plan['warnings'], plan['rules_now']), ([check, self.LINE], dict(line='total 5+', open=True)), plan)
        self.assertEqual(self.app.plan(self.shot(100, other_board(), 'combo5'))['warnings'], [check])
        self.moved(name='combo5', flags=flags)
        self.app.rules(flags)
        plan = self.app.plan(self.shot(100, other_board(), 'combo5'))
        self.assertEqual((plan['warnings'], plan['rules_now']['open']), ([self.LINE], False), plan)

    def test_only_a_bar_that_is_full_before_and_after_with_the_same_wave(self):
        for name, before, after, expect in (('a lower bar', 80, 60, ('same', 'same')), ('damage from a full bar', 100, 60, ('same', 'same')), ('a bar that ended', 80, 99, ('unknown', 'ended'))):
            with self.subTest(name):
                answer = self.moved(before, after)
                self.assertEqual((answer['wave'], answer['sub_wave']), expect, answer)
                self.assertNotIn('NEW enemy', ' '.join(answer['why']))
                plan = self.app.plan(self.shot(after, other_board()), wave_step=dict(step='same'))
                self.assertNotIn(self.LINE, plan['warnings'])
        type(self).screen = {}
        self.app.start()   # no battle screen: `unknown`, and the question `wave_unsure` stands there, not this line
        plan = self.go(self.shot(), self.shot())
        type(self).screen = dict(dialog=['ok'])
        answer = self.judged(plan, self.shot(100, other_board()))
        type(self).screen = {}
        self.assertEqual((answer['wave'], self.session.need_step.code), ('unknown', 'wave_unsure'), answer)
        self.assertEqual(self.app.plan(self.shot(100, other_board()))['refused']['code'], 'wave_unsure')
        self.assertEqual(self.app.plan(self.shot(100, other_board()), wave_step=dict(step='same'))['warnings'], [self.ICON])   # the user answered the question; no line

    def test_the_wave_steps(self):
        """The step `same` (the user looked) keeps the line for the path that follows; the step `next` and a new move answer it."""
        self.moved()
        plan = self.app.plan(self.shot(100, other_board()), wave_step=dict(step='same'))
        self.assertEqual(plan['warnings'][-1], self.LINE, plan)
        self.moved()
        plan = self.app.plan(self.shot(100, other_board()), wave_step=dict(step='next'))
        self.assertEqual((plan['wave'], plan['warnings']), (2, [self.ICON]), plan)
        self.moved()   # the plan of an auto-wave turn never has the line, and it uses it up
        plan = self.app.plan(self.shot(100, other_board()), wave_step=dict(step='same', mode='auto-wave', icon_read='unknown'))
        self.assertEqual((plan['warnings'], plan['auto']['may_continue']), ([], True), plan)
        self.assertEqual(self.app.plan(self.shot(100, other_board()), wave_step=dict(step='same', mode='preview'))['warnings'], [self.ICON])

    def test_a_planning_frame_after_a_move_without_a_result(self):
        """Preview, a client that sends no result: the next planning frame is judged as the frame after the move, and the line is the last one there too."""
        self.app.start()
        self.go(self.shot(), self.shot())
        plan = self.app.plan(self.shot(100, other_board()))
        self.assertEqual(len(plan['warnings']), 3, plan)
        self.assertIn('was full before and after the move', plan['warnings'][0])   # the words of the tools, as before
        self.assertEqual(plan['warnings'][1:], [self.ICON, self.LINE], plan)

    def test_the_stop_of_auto_wave_names_both_readings_and_both_keys(self):
        self.auto(self.shot())
        plan = self.go(self.shot(), self.shot())
        answer = self.judged(plan, self.shot(100, other_board()))
        text = 'The enemy HP bar is still full. No damage: tap Auto. A NEW enemy: tap Next wave.'
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['auto']['may_continue'], answer['auto']['code'], answer['auto']['phone']), ('same', 'unknown', False, 'no_damage', text), answer)
        self.assertEqual(phone_texts.STOPS['no_damage'], text)
        self.assertIn('or a NEW enemy with a full bar', answer['auto']['reason'])
        self.assertIn('or a NEW enemy with a full bar', answer['why'][1])
        refused = self.app.plan(self.shot(100, other_board()))['refused']   # as before: auto-wave has stopped, and only a wave step goes on
        self.assertEqual((refused['code'], refused['phone']), ('auto_stopped', text), refused)


class LastHit(Http):
    """Work order 138, point 12 (the first live session of the app): a living enemy whose HP bar reads empty stopped auto-wave at each start with `wave_not_same`. It has its own code and text
    now, before the search; auto-wave does NOT play it (the owner decides later if it may), preview does."""

    def refused(self, answer):
        refused = answer['refused']
        self.assertEqual((refused['code'], refused['phone'], refused['again'], refused['cells']), ('last_hit', phone_texts.LATER['last_hit'], 'look', []), answer)
        self.assertNotIn('search', answer)
        self.assertEqual((answer['auto']['may_continue'], answer['auto']['code'], answer['auto']['phone']), (False, 'last_hit', phone_texts.LATER['last_hit']), answer)

    def test_auto_wave_does_not_plan_for_an_empty_bar(self):
        self.auto()
        self.refused(self.app.plan(raw(filled(0))))   # after a wave step there is no frame to compare with: the bar itself says it
        self.assertEqual(self.app.plan(raw(filled(0)))['refused']['code'], 'auto_stopped')
        self.assertEqual(self.app.plan(raw(filled(1)), wave_step=dict(step='same', icon_read='unknown'))['auto']['may_continue'], True)   # one percent is a bar

    def test_the_move_that_empties_the_bar_and_the_way_to_the_last_hit(self):
        self.auto()
        plan = self.go(raw(filled(20)), raw(filled(20)))
        answer = self.judged(plan, raw(filled(0), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['enemy_hp']), ('unknown', 'ended', '0%'), answer)
        self.assertEqual((answer['auto']['may_continue'], answer['auto']['code'], answer['auto']['phone']), (False, 'last_hit', phone_texts.LATER['last_hit']), answer)
        self.assertEqual(self.app.plan(raw(filled(0), other_board()))['refused']['code'], 'hp_bar_ended')   # point 11: first the word of the user
        self.refused(self.app.plan(raw(filled(0), other_board()), wave_step=dict(step='same', icon_read='unknown')))   # Auto again: not played
        plan = self.app.plan(raw(filled(0), other_board()), wave_step=dict(step='same', mode='preview'))   # Plan: the user gives the last hit with Go
        self.assertIn('plan', plan, plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: raw(filled(0), other_board()))['go'])

    def test_an_empty_bar_on_the_live_frame(self):
        self.auto()
        plan = self.app.plan(raw(filled(1)))
        answer = self.app.confirm(plan['plan'], lambda: raw(filled(0)))   # the bar fell to nothing between the two captures
        self.assertEqual((answer['go'], answer.get('again')), (False, None), answer)
        self.refused(answer)
        self.assertEqual(self.app.confirm(plan['plan'], lambda: raw(filled(1)))['refused']['code'], 'plan_gone')

    def test_another_enemy_with_an_empty_bar_is_not_this_case(self):
        """Negative: the code needs the same wave by the rule. Another picture behind an empty bar, or an empty bar where a full one was read after the last move, is `wave_not_same`."""
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80)))
        answer = self.judged(plan, raw(filled(60), other_board()))
        self.assertTrue(answer['auto']['may_continue'], answer)
        refused = self.app.plan(raw(filled(0, art=200), other_board()))['refused']   # the planning frame against the frame after the move
        self.assertEqual(refused['code'], 'wave_not_same', refused)
        self.auto()
        plan = self.app.plan(raw(filled(1)))
        self.assertEqual(self.app.confirm(plan['plan'], lambda: raw(filled(0, art=200)))['refused']['code'], 'wave_not_same')
        self.auto()   # review 138, L7: two bars before, and ONE bar that reads 0 on the next capture without a move: the upper bar is gone (`bar_changed`), so another bar followed. Not the last hit
        self.assertEqual(wave_look.judge_frames(drag.raw_frame(frame(bars='two_a11')), filled(0), moved=False).bar_changed, True)
        plan = self.app.plan(frame(bars='two_a11'))
        refused = self.app.confirm(plan['plan'], lambda: raw(filled(0)))['refused']
        self.assertEqual(refused['code'], 'wave_not_same', refused)
        self.assertIn('the upper bar', refused['text'])


class TooOld(Http):
    """Review 137 (for issue #120): the short text of `capture_too_old` said `Capturing again.` also where nothing captures by itself. The code stays (the app keeps the word about the
    enemy icon after it); the text says what the user must tap. core.PHONE is not changed: the text goes with the answer."""

    def late(self):
        self.clock.forward(3.01)
        return raw(filled(80))

    def said(self, answer):
        refused = answer['refused']
        return refused['code'], refused['again'], refused['phone'], (answer.get('again') or {}).get('code'), (answer['auto'] or {}).get('phone')

    def test_preview_says_what_to_tap(self):
        self.app.start()
        plan = self.app.plan(raw(filled(80)))['plan']
        for _ in range(core.TRIES - 1):   # the plan waits for another Go of the user (work order 147: the answer has the wish `again` in preview too; the app follows it in auto-wave only)
            self.assertEqual(self.said(self.app.confirm(plan, self.late)), ('capture_too_old', 'fresh_frame', phone_texts.LATER['too_old_go'], 'too_old', None))
        self.assertEqual(self.said(self.app.confirm(plan, self.late)), ('capture_too_old', 'new_plan', phone_texts.LATER['too_old_plan'], None, None))   # the fifth picture: the plan is closed

    def test_auto_wave_says_capturing_again_only_while_the_service_asks_for_it(self):
        self.auto()
        plan = self.app.plan(raw(filled(80)))['plan']
        for _ in range(core.TRIES - 1):   # the checks ended too late: the service asks for another capture, and the app takes it by itself
            self.assertEqual(self.said(self.app.confirm(plan, self.late)), ('capture_too_old', 'fresh_frame', core.PHONE['capture_too_old'], 'too_old', core.PHONE['capture_too_old']))
        self.assertEqual(self.said(self.app.confirm(plan, self.late)), ('capture_too_old', 'new_plan', phone_texts.LATER['too_old_auto'], None, phone_texts.LATER['too_old_auto']))   # the fifth one: auto has stopped
        self.assertEqual(self.session.stop.code, 'capture_too_old')   # the code of the stop is the one that the app keeps the word for
        self.auto()
        plan = self.app.plan(raw(filled(80)))['plan']
        answer = self.app.confirm(plan, lambda: raw(filled(80)), captured_ms_ago=5000)   # a picture from before its ticket: the capture is at fault, the service asks for no other one
        self.assertEqual(self.said(answer), ('capture_too_old', 'fresh_frame', phone_texts.LATER['too_old_auto'], None, phone_texts.LATER['too_old_auto']))

    def test_the_stop_after_an_ended_bar_names_both_keys(self):
        self.assertIn('tap Auto', phone_texts.STOPS['bar_ended'])
        self.assertIn('tap Next wave', phone_texts.STOPS['bar_ended'])
        self.assertEqual(len(core.PHONE), 40)
        self.assertEqual(core.PHONE['capture_too_old'], 'The picture was too old. Capturing again.')   # the copy of the app stays equal


def once(real):
    """REAL(frame, ...) that reads each frame object only once: for a test that compares every pair of a few frames."""
    known = {}

    def read(frame, *a):
        if (id(frame), *a) not in known:
            known[(id(frame), *a)] = real(frame, *a)
        return copy.deepcopy(known[(id(frame), *a)])
    return read


class Rules(unittest.TestCase):
    def test_the_flags_are_those_of_spin_sh(self):
        text = (seam.SCRIPTS / 'spin.sh').read_text(encoding='utf-8')
        names = dict(re.findall(r"^(target|letters|color)='(.*)'$", text, re.M))
        found = {}
        for keys, pattern in re.findall(r'^\s+(--[a-z0-9|-]+)\)\s+pattern=["\'](\S+)["\'] ;;', text, re.M):
            pattern = re.sub(r'\$\{?(\w+)\}?', lambda m: names.get(m[1], m[0]), pattern)
            found.update({key: pattern for key in keys.split('|')})
        self.assertEqual(set(found) - set(rules.FLAGS), {'--defender', '--team', '--shocked-series'})
        self.assertEqual(set(rules.FLAGS) - set(found), set())
        samples = ['auto', 'off', 'max', '5', '5+', '05+', '100+', 'w', 'w,f', 'w,x', 'water', 'water,fire', 'keep:2', 'keep:0', 'clear_all', '0,4', '5,5', '1,1+2,2', '3', '30', '129', '130', '5000', '500', '3,w', '4,a', 'h,30', 'h,31',
                   '0', '0,1,2', '5\n', ' 5', '']
        shape = lambda value: (bool(re.fullmatch(rules.FLAGS['--shape-groups'], value, re.A)), bool(re.search(found['--shape-groups'], value, re.A)))   # noqa: E731
        self.assertEqual({value: shape(value) for value in ('T,1', '+,3,h', 'T,2,w', 'L,2', 'L,1,w', 'T', 'T,4', '+,0', 'T,1,x', 'T,1,w,f')},   # work order 177: the row has the L too, and spin.sh gets it as --l-groups (rules.typed)
                         {**dict.fromkeys(('T,1', '+,3,h', 'T,2,w'), (True, True)), **dict.fromkeys(('L,2', 'L,1,w'), (True, False)), **dict.fromkeys(('T', 'T,4', '+,0', 'T,1,x', 'T,1,w,f'), (False, False))})
        for flag in rules.FLAGS:
            pattern = found[flag]
            for value in samples:
                self.assertEqual(bool(re.fullmatch(rules.FLAGS[flag], value, re.A)), bool(re.search(pattern.replace('$', r'\Z'), value, re.A)), (flag, value))

    def test_flags_that_cannot_go_together(self):
        for bad in ({'--first-runes': '9+', '--first-combos': '3+'}, {'--l-groups': '2', '--squares': '3,w'}, {'--l-groups': '2', '--first-wave-no': 'w'}, {'--l-groups': '2', '--2-match': 'h'}, {'--2-match': 'h,'}, {'--search-ms': '9'}, {'first-combos': '3'}, {'--first-combos': 3}):
            with self.assertRaises(ValueError):
                rules.check_flags(bad)
        rules.check_flags({'--l-groups': '2', '--max-moves': '30'})

    def bar(self, lower, upper=None, x0=100, x1=440):
        return dict(x0=x0, x1=x1, upper=upper, lower=lower)

    def test_each_bar_is_a_sub_wave(self):
        b = self.bar
        for before, after, said in (
                ([b(80)], [b(60)], 'same'), ([b(80)], [b(80)], 'same'), ([b(100)], [b(60)], 'same'), ([b(100, 60)], [b(100, 20)], 'same'), ([b(60), b(50, x0=0, x1=80)], [b(60), b(40, x0=0, x1=80)], 'same'),
                ([b(60)], [b(100)], 'ended'), ([b(60)], [b(0)], 'ended'), ([b(100, 20)], [b(100)], 'ended'), ([b(100, 20)], [b(60)], 'ended'), ([b(100, 20)], [b(100, 100)], 'ended'), ([b(60), b(50)], [b(60)], 'ended'),
                ([b(100)], [b(100)], 'unknown'), ([b(100, 100)], [b(100, 100)], 'unknown'), ([b(60)], [b(70)], 'unknown'), ([b('?')], [b(60)], 'unknown'), ([b(60)], [b('?')], 'unknown'), ([b(100, '?')], [b(100, 5)], 'unknown'),
                ([], [b(60)], 'unknown'), ([b(60)], [], 'unknown'), ([b(60)], [b(60), b(60)], 'unknown'), ([b(60)], [b(50, x0=150)], 'unknown'), ([b(60)], [b(60, 90)], 'unknown'), ([b(100, 50)], [b(40, 50)], 'unknown')):
            self.assertEqual(rules.sub_wave(before, after)[0], said, (before, after))
        self.assertEqual(rules.sub_wave([b(100)], [b(100)], moved=False)[0], 'same')

    def test_the_service_and_the_tools_have_one_rule(self):
        """Work order 126: the HP-bar answer of the service is the one of the wave signal of the tools, for the same two frames."""
        names = ('two_a81', 'two_a40', 'two_a11', 'one_a100', 'one_b5', 'one_c100', 'video_a', 'glow_left', 'glow_right', 'alone_pair', None)
        shots = {**{name: drag.raw_frame(frame(bars=name)) for name in names}, 'three': three_bars(), 'other': three_bars(art=200), 'one': filled(100, art=200)}
        names = (*names, 'three', 'other', 'one')
        for module, name in ((wave_change, 'fingerprint'), (bar_ends, 'read')):
            self.enterContext(patch.object(module, name, once(getattr(module, name))))
        for before in names:
            for after in names:
                for moved in (True, False):
                    verdict = wave_change.judge_frames(shots[before], shots[after], moved=moved)
                    tools = lambda name: rules.bars(shots[name], arena=True)   # noqa: E731  the reading of the tools alone
                    self.assertEqual((verdict.sub_wave, verdict.sub_reason), rules.sub_wave(tools(before), tools(after), moved=moved), (before, after, moved))
                    own = wave_look.judge_frames(shots[before], shots[after], moved=moved)   # work order 130: the same answer wherever the tools can read every bar
                    self.assertFalse(verdict.changed == 'yes' and own.changed == 'unsure', (before, after, moved))   # only a proof of the same wave replaces `another wave`
                    if not any(name in ('video_a', 'glow_left', 'glow_right', 'three', 'other') for name in (before, after)):
                        self.assertEqual((own.changed, own.sub_wave, own.sub_reason), (verdict.changed, verdict.sub_wave, verdict.sub_reason), (before, after, moved))
        self.assertIs(rules.sub_wave.__globals__['wave_change'], wave_change)
        for module in (core, wave_look):
            self.assertNotIn('rules.sub_wave(', Path(module.__file__).read_text(encoding='utf-8'))   # they read Verdict.sub_wave of wave_change

    def test_the_bars_of_real_pictures(self):
        read = lambda name: rules.bars(drag.raw_frame(frame(bars=name)))   # noqa: E731
        self.assertEqual([(b['upper'], b['lower']) for b in read('two_a40')], [(40, 100)])
        self.assertEqual([(b['upper'], b['lower']) for b in read('one_b5')], [(None, 5)])
        self.assertEqual([(b['upper'], b['lower']) for b in read('video_a')], [(81, 100)])   # the tools say `?`: the two ends of each bar (bar_ends.py) say more
        self.assertFalse(rules.readable(rules.bars(drag.raw_frame(frame(bars='video_a')), arena=True)))
        self.assertEqual(rules.sub_wave(read('two_a81'), read('two_a40'))[0], 'same')
        self.assertEqual(rules.sub_wave(read('two_a11'), read('one_a100'))[0], 'ended')


class Touch(unittest.TestCase):
    def test_the_event_list_is_what_drag_py_writes(self):
        """The packets and the pauses of the real drag.send_once into a recorder, against the finished list of the bridge."""
        for path in ([(2, 1), (3, 1), (3, 2), (2, 2), (1, 2)], [(0, 0), (1, 0)], [(5, 4), (5, 3), (4, 3), (4, 4), (3, 4), (3, 3), (3, 2), (2, 2)]):
            written, clock = [], [100.0]

            class Clock:
                monotonic = staticmethod(lambda: clock[0])
                time_ns = staticmethod(time.time_ns)

                @staticmethod
                def sleep(seconds):
                    clock[0] += seconds

            class Stream:
                stdin, returncode = None, 0

                @staticmethod
                def check_status():
                    pass

            @contextlib.contextmanager
            def stream(_adb, _attempt):
                yield Stream

            def write(_stream, packet):
                written.append((round((clock[0] - 100) * 1000), packet))
            board = drag.board(drag.raw_frame(frame()))
            with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', dict(TOS_DRAG_SCHEDULE='host', TOS_DRAG_OBSERVER='raw')), patch.object(drag, 'time', Clock), patch.object(drag, 'maatouch_stream', stream), \
                    patch.object(drag, 'device_ready'), patch.object(drag, 'capture_ready'), patch.object(drag, 'capture_raw', return_value=frame()), patch.object(drag, 'write_packet', write), patch.object(drag, 'observe_board'):
                drag.send_once(('none', 'BRIDGE'), path, board, Path(tmp) / 'gate.raw', drag.Attempt(), log=lambda _: None, profile=touch_profile.FAST_HOLD)
            touch = core.Bridge._touch(dict(path=path))
            self.assertEqual([(t, touch_profile.packet(kind, x, y)) for t, kind, x, y in touch['events']], written)
            self.assertEqual([k for _, k, *_ in touch['events']].count('d'), 1)
            self.assertEqual((touch['profile'], touch['events'][-1][:2]), ('fast-hold', [touch['ms'], 'u']))


class Nodes(unittest.TestCase):
    CMD = ['node', str(turn.PHONE / 'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb']

    def setUp(self):
        self.pool = nodepool.Pool()
        self.addCleanup(self.pool.close)

    def how(self):
        return [how for _, _, _, how in self.pool.take_calls()]

    def test_a_warm_reading_is_the_reading_of_a_new_process(self):
        for picture in (frame(), frame(other_board())):
            data = turn.frame_input(drag.raw_frame(picture))
            new = subprocess.run(self.CMD, input=data, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            warm = self.pool.run(self.CMD, input=data)
            self.assertEqual((warm.returncode, warm.stdout.splitlines()), (new.returncode, new.stdout.splitlines()))
            self.assertEqual(self.pool.run(self.CMD, input=data).stdout, warm.stdout)
        self.assertEqual(self.how(), ['warm', 'memory'] * 2)

    def test_a_fault_of_the_reader_is_answered_by_a_new_process(self):
        short = self.pool.run(self.CMD, input=b'12')   # autospin.js ends with an error: the reader must not hide it
        self.assertNotEqual(short.returncode, 0)
        self.assertIn(b'Incomplete turn frame', short.stdout)
        data = turn.frame_input(drag.raw_frame(frame()))
        self.assertIn(b'ORDINARY_CELLS', self.pool.run(self.CMD, input=data).stdout)

    def test_a_search_has_its_own_process_and_is_never_remembered(self):
        cmd = [*self.CMD[:2], '--spin-frame', '--dry', '--raw-board-log', '--first-combos=3+', '--search-ms=0', '--search-states=20000']
        data = turn.frame_input(drag.raw_frame(frame()))
        clean = lambda text: re.sub(rb'ms=\d+', b'', text)   # noqa: E731
        runs = [clean(self.pool.run(cmd, input=data).stdout) for _ in range(2)]
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(runs[0].splitlines(), clean(subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout).splitlines())
        self.assertNotIn('memory', self.how())

    def test_a_search_that_takes_too_long_is_ended(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.pool.run([*self.CMD[:2], '--spin-frame', '--dry', '--first-combos=9+', '--search-ms=0'], input=turn.frame_input(drag.raw_frame(frame())), timeout=0.05)
        self.assertEqual([what for what, *_ in self.pool.take_calls()], ['solve'])   # work order 166: its time is in the table too

    def test_a_search_beside_the_readings_is_ended_too(self):
        """Review 166, L5: in the service each search runs beside the readings of the gate check (Pool.beside). The time limit of a climb must hold on that way too."""
        ran = []
        self.pool.beside = lambda: ran.append(1)
        self.addCleanup(setattr, self.pool, 'beside', None)
        with self.assertRaises(subprocess.TimeoutExpired):
            self.pool.run([*self.CMD[:2], '--spin-frame', '--dry', '--first-combos=9+', '--search-ms=0'], input=turn.frame_input(drag.raw_frame(frame())), timeout=0.05)
        self.assertEqual((ran, [what for what, *_ in self.pool.take_calls()]), ([1], ['solve']))

    def test_the_search_whose_plan_is_played(self):
        """Work order 166 (review 164, L4): under the green grid the tools make several searches, and the log of the plan is the output of one of them."""
        data, outs = turn.frame_input(drag.raw_frame(frame())), {}
        for floor in ('3+', '4+', '20+'):   # the last one has no path
            outs[floor] = self.pool.run([*self.CMD[:2], '--spin-frame', '--dry', '--raw-board-log', f'--first-combos={floor}', '--search-ms=0', '--search-states=20000'], input=data).stdout
        for floor, out in outs.items():
            self.assertIn(f'--first-combos={floor}', self.pool.played(out))
            self.assertIn(f'--first-combos={floor}', self.pool.played(b'OWNER_CELLS=3,1:h\n' + out))   # the log of a plan with a rune that the owner set has one line more (issue #152, REL2-L2)
        self.assertIn('--first-combos=20+', self.pool.played(b'another text'))   # no such search: the last one, as before
        self.pool.take_calls()
        self.assertEqual((self.pool.searches, self.pool.played(outs['3+'])), ([], self.pool.last_search))   # the next plan starts with none


if __name__ == '__main__':
    unittest.main()
