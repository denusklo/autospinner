"""Work order 120: the bridge through its HTTP interface. No recordings, no device, no adb: the frames are the fixtures of the tools (a gallery board, HP bars, two GO/END boards) on a grey
picture. The planner, the gate (drag.execute_plan) and the wave rules are the real ones; only the text reading of the screen (turn.scan, OCR) is a stand-in, because no fixture has a HUD."""
import contextlib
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
import core  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import enemy  # noqa: E402
import nodepool  # noqa: E402
import numpy as np  # noqa: E402
import replay_client  # noqa: E402
import replay_session  # noqa: E402
import rules  # noqa: E402
import server  # noqa: E402
import status  # noqa: E402
import touch_profile  # noqa: E402
import turn  # noqa: E402
import wave_change  # noqa: E402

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
again = replay_client.another   # the same screen in a second capture


def raw(image, board=None):
    """Raw bytes of IMAGE as a new capture: a running number in the first pixel, because two captures of a phone are never the same bytes."""
    image = image.copy()
    if board is not None:
        image[620:1070] = board
    image[0, 0] = tuple(next(COUNT).to_bytes(3, 'little'))
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()


def frame(board=PLAIN, bars='one_b5', art=45, arena=False):
    """Raw bytes of a frame: BOARD, the HP bars of the fixture BARS (None: no bar), ART = the enemy picture, ARENA = the mark of the arena."""
    out = np.full((1170, 540, 3), 45, np.uint8)
    out[150:420] = art
    if bars:
        out[424:458, 88:456] = cv2.imread(str(FIX / 'wo117' / f'bars-{bars}.png'))
    if arena:
        out[wave_change.ARENA_AT] = cv2.imread(str(wave_change.ARENA_MARK))
    return raw(out, board)


def filled(percent, arena=False):
    """A frame with one HP bar at PERCENT (the full bar of the fixture with its right part empty)."""
    out = drag.raw_frame(frame(bars='one_a100', arena=arena)).copy()
    (x0, x1, _), = enemy.hp_bars(out)
    out[447:451, x0 + round((x1 - x0) * percent / 100):x1] = (12, 13, 12)
    return out


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.service = replay_client.Service(Path(cls.tmp.name), warm=False, speeds=dict(full=(FEW, None)))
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

    def setUp(self):
        type(self).screen = {}
        self.app = self.service.app()
        self.addCleanup(self.app.http.close)

    @property
    def bridge(self):
        return self.service.bridge

    @property
    def session(self):
        return self.bridge.session

    def auto(self, first=None):
        """An auto-wave session (the icon of the fixture picture is said to be read)."""
        self.app.start(mode='preview')
        label = self.app.plan(first or raw(filled(80)))['enemy_icon']
        self.app.start(mode='auto-wave')
        self.app.post('session/wave', dict(step='same', icon_read=label))

    def go(self, planning, live):
        plan = self.app.plan(planning)
        self.assertIn('plan', plan, plan)
        answer = self.app.confirm(plan['plan'], lambda: live)
        self.assertTrue(answer.get('go'), answer)
        return plan['plan']

    def after(self, plan, picture):
        """The two settled frames after a move; the clock of the second one is moved instead of a wait."""
        first = self.app.result(plan, picture)
        self.assertFalse(first['settled'], first)
        self.earlier()
        return self.app.result(plan, again(picture))

    def earlier(self):
        """The first frame after the move came 1.5 s earlier, on both clocks."""
        when, board = self.session.move['seen']
        self.session.move.update(seen=(when - 1.5, board), seen_stamp=self.session.move['seen_stamp'] - 1_500_000_000)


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
        one = frame()
        answer = self.app.confirm(self.app.plan(one)['plan'], lambda: one)
        self.assertEqual((answer['go'], answer['refused']['code'], answer['refused']['again']), (False, 'old_frame', 'fresh_frame'))

    def test_a_stale_frame_by_the_clock_of_the_service(self):
        """The real limit of drag.send_once with the time since the ticket: the ticket is made 3 s older."""
        plan = self.start_plan()

        def late():
            ticket, when = self.session.plan['ticket']
            self.session.plan['ticket'] = ticket, when - 3.0
            return frame()
        for _ in range(core.TRIES - 1):
            answer = self.app.confirm(plan, late)
            self.assertEqual((answer['refused']['code'], answer['refused']['again']), ('capture_too_old', 'fresh_frame'))
            self.assertRegex(answer['refused']['text'], 'exceeds 3.0 s')
        self.assertEqual(self.app.confirm(plan, late)['refused']['again'], 'new_plan')   # the fifth live frame is the last one
        self.assertEqual(self.app.confirm(plan, lambda: frame())['refused']['code'], 'plan_gone')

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
        plan = self.start_plan()
        self.session.plan['received'] = time.monotonic() - 0.5
        began = time.monotonic()
        self.app.post('ticket', dict(plan=plan))
        self.assertGreaterEqual(time.monotonic() - began, 0.25)

    def test_a_plan_expires(self):
        plan = self.start_plan()
        self.session.plan['call']['expires'] -= 200
        self.assertEqual(self.app.confirm(plan, lambda: frame())['refused']['code'], 'plan_expired')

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
        with patch.dict(self.bridge.speeds, core.SPEEDS):   # what server.py starts: `full` gives the solver no search option, as spin.sh
            for fields, ran, wanted in (({}, 'full', []), (dict(speed='fast'), 'fast', ['--search-ms=2000'])):
                self.assertEqual(self.app.start(flags={'--first-combos': '3+'}, **fields), None)
                search = self.app.plan(frame())['search']
                self.assertEqual((search['speed'], search['ran'], search['cut_by_time'], search['limit_ms']), (ran, ran, False, 2000 if wanted else 8000), search)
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

    def test_a_search_that_its_time_ended(self):
        cut = lambda text, ms, seconds: core.Bridge._cut(text, [f'--search-ms={ms}'] if ms is not None else [], seconds)['cut_by_time']   # noqa: E731
        self.assertTrue(cut('[TOS] LADDER_WORK states=1 of 9 ms=8001 stopped_by=time result=found', 9000, 1))
        self.assertTrue(cut('reason=NOT_FOUND after ladder to beam=300 maxPath=60 (time cap used, 0 of 7 rungs ran)', 9000, 1))
        self.assertTrue(cut('', 2000, 2.1) and cut('', None, 8.1))
        self.assertFalse(cut('', 2000, 1.9) or cut('', None, 7.9) or cut('', 0, 30) or cut('stopped_by=states', 2000, 1))

    def test_a_kept_frame_has_an_age_limit(self):
        self.app.start(flags={'--first-combos': '3+'})
        name = self.app.plan(frame())['frame_ids'][0]
        shots, when = self.session.kept[name]
        self.session.kept[name] = shots, when - 120
        self.assertIn('plan', self.app.plan(frame=name))
        self.session.kept[name] = shots, when - 181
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
        return plan, self.after(plan, after)

    def test_same_wave_and_a_lower_bar_go_on_with_the_result_frame(self):
        plan, answer = self.played(after := raw(filled(60), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['settled'], answer['auto']), ('same', 'same', True, dict(may_continue=True, reason=None)), answer)
        following = self.app.plan(frame=answer['frame_ids'][0])
        self.assertIn('plan', following, following)
        self.assertNotEqual(following['plan'], plan)
        self.assertEqual(self.app.confirm(following['plan'], lambda: after)['refused']['code'], 'old_frame')

    def stopped(self, answer):
        self.assertFalse(answer['auto']['may_continue'], answer)
        self.assertEqual(self.app.plan(raw(filled(60), other_board()))['refused']['code'], 'wave_step' if answer.get('wave') == 'changed' else 'auto_stopped')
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
        self.assertEqual((answer['wave'], answer['sub_wave']), ('same', 'ended'))
        self.stopped(answer)

    def test_every_bar_of_a_two_bar_enemy(self):
        """Work order 126 (issue #80): the upper bar is the active one. It may fall; when it is gone a sub-wave ended; a damaged upper bar is never a new wave; a bar that is not readable is unknown."""
        def played(before, after, **look):
            self.auto()
            plan = self.go(frame(bars=before), frame(bars=before))
            return self.after(plan, frame(other_board(), bars=after, **look))
        answer = played('two_a81', 'two_a40')
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['enemy_hp'], answer['auto']['may_continue']), ('same', 'same', '40%+100%', True), answer)
        answer = played('two_a11', 'one_a100')
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['signal']), ('same', 'ended', 'wave_changed=no bar_changed=yes sub_wave=ended wave_seen=1'), answer)
        self.assertIn('the upper bar of a two-bar enemy is gone', answer['auto']['reason'])
        answer = played('two_a81', 'two_a40', art=200)   # an effect round the boss: the lower bar is full, the old signal said `changed`
        self.assertEqual((answer['wave'], answer['sub_wave']), ('unknown', 'same'), answer)
        self.assertIn('a bar is damaged', answer['auto']['reason'])
        for hidden in ('video_a', 'glow_right'):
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
        self.assertEqual(self.app.plan(frame(bars=None))['refused']['code'], 'enemy_bar_unreadable')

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
        self.earlier()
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


class OldFrames(Http):
    """Review 120 round 1: an old picture never counts as a new capture."""

    def start_plan(self):
        self.app.start(flags={'--first-combos': '3+'})
        return self.app.plan(frame())['plan']

    def test_a_live_frame_that_was_too_old_is_not_fresh_with_a_new_ticket(self):
        plan, live = self.start_plan(), frame()

        def late():
            ticket, when = self.session.plan['ticket']
            self.session.plan['ticket'] = ticket, when - 3.2
            return live
        self.assertEqual(self.app.confirm(plan, late)['refused']['code'], 'capture_too_old')
        answer = self.app.confirm(plan, lambda: live)
        self.assertEqual((answer['go'], answer['refused']['code'], answer['refused']['again']), (False, 'old_frame', 'fresh_frame'))
        self.assertIn('`confirm`', answer['refused']['text'])
        self.assertTrue(self.app.confirm(plan, frame)['go'])

    def test_a_frame_from_before_the_ticket(self):
        """The age comes from the time stamp of the picture: 4 s then. A picture that came before is found also when the phone says 0."""
        plan = self.start_plan()
        self.assertEqual(self.app.confirm(plan, frame, captured_ms_ago=4000)['refused']['code'], 'capture_too_old')
        asleep = frame()
        with self.assertRaisesRegex(ValueError, '^400 '):   # a request that is not valid counts too
            self.app.post('plan', dict(device='x'), [asleep])
        plan = self.app.plan(frame())['plan']
        self.assertEqual(self.app.confirm(plan, lambda: asleep, captured_ms_ago=0)['refused']['code'], 'old_frame')

    def test_the_same_result_picture_twice_never_settles(self):
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80)))
        after = raw(filled(60), other_board())
        self.assertFalse(self.app.result(plan, after)['settled'])
        self.earlier()
        answer = self.app.result(plan, after)
        self.assertEqual((answer['refused']['code'], answer['auto']['may_continue']), ('old_frame', False))
        answer = self.app.result(plan, again(after))   # a real second capture is judged, and auto-wave stays stopped until the step of the user
        self.assertEqual((answer['settled'], answer['wave'], answer['auto']['may_continue']), (True, 'same', False))

    def test_every_call_and_every_format(self):
        self.app.start(flags={'--first-combos': '3+'})
        one = frame()
        plan = self.app.plan(one)
        png = cv2.imencode('.png', drag.raw_frame(one))[1].tobytes()
        self.assertEqual(self.app.plan(one)['refused']['code'], 'old_frame')
        self.assertEqual(self.app.plan(png)['refused']['code'], 'old_frame')   # the same pixels in other bytes
        self.assertEqual(self.app.read(one)['refused']['code'], 'old_frame')
        plan = self.go(frame(), live := frame())
        self.assertEqual(self.app.result(plan, live)['refused']['code'], 'old_frame')
        self.app.start(flags={'--first-combos': '3+'})   # another session has its own memory
        self.assertIn('plan', self.app.plan(one))
        two = frame()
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
        self.assertEqual((answer['wave'], answer['signal']), ('same', 'wave_changed=no bar_changed=yes sub_wave=ended wave_seen=1'))
        self.assertEqual(self.code(self.app.plan(raw(filled(100), other_board()))), 'plan')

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
        self.assertEqual(self.code(self.app.plan(self.other())), 'wave_not_same')   # another enemy than the one that was read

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


class Rules(unittest.TestCase):
    def test_the_flags_are_those_of_spin_sh(self):
        text = (seam.SCRIPTS / 'spin.sh').read_text(encoding='utf-8')
        names = dict(re.findall(r"^(target|letters|color)='(.*)'$", text, re.M))
        found = {}
        for keys, pattern in re.findall(r'^\s+(--[a-z|-]+)\)\s+pattern=["\'](\S+)["\'] ;;', text, re.M):
            pattern = re.sub(r'\$\{?(\w+)\}?', lambda m: names.get(m[1], m[0]), pattern)
            found.update({key: pattern for key in keys.split('|')})
        self.assertEqual(set(found) - set(rules.FLAGS), {'--defender', '--team', '--shocked-series'})
        self.assertEqual(set(rules.FLAGS) - set(found), set())
        samples = ['auto', 'off', 'max', '5', '5+', '05+', '100+', 'w', 'w,f', 'w,x', 'water', 'water,fire', 'keep:2', 'keep:0', 'clear_all', '0,4', '5,5', '1,1+2,2', '3', '30', '129', '130', '5000', '500', '3,w', '4,a', 'h,30', 'h,31',
                   '0', '0,1,2', '5\n', ' 5', '']
        for flag in rules.FLAGS:
            pattern = found[flag]
            for value in samples:
                self.assertEqual(bool(re.fullmatch(rules.FLAGS[flag], value, re.A)), bool(re.search(pattern.replace('$', r'\Z'), value, re.A)), (flag, value))

    def test_flags_that_cannot_go_together(self):
        for bad in ({'--first-runes': '9+', '--first-combos': '3+'}, {'--l-groups': '2', '--squares': '3,w'}, {'--l-groups': '2', '--first-wave-no': 'w'}, {'--search-ms': '9'}, {'first-combos': '3'}, {'--first-combos': 3}):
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
        shots = {name: drag.raw_frame(frame(bars=name)) for name in names}
        for before in names:
            for after in names:
                for moved in (True, False):
                    verdict = wave_change.judge_frames(shots[before], shots[after], moved=moved)
                    self.assertEqual((verdict.sub_wave, verdict.sub_reason), rules.sub_wave(rules.bars(shots[before]), rules.bars(shots[after]), moved=moved), (before, after, moved))
        self.assertIs(rules.sub_wave.__globals__['wave_change'], wave_change)
        source = (Path(core.__file__)).read_text(encoding='utf-8')
        self.assertNotIn('rules.sub_wave(', source)   # core.py reads Verdict.sub_wave of wave_change.judge_frames and wave_change.update
        self.assertEqual(source.count('verdict.sub_wave, verdict.sub_reason'), 3)

    def test_the_bars_of_real_pictures(self):
        read = lambda name: rules.bars(drag.raw_frame(frame(bars=name)))   # noqa: E731
        self.assertEqual([(b['upper'], b['lower']) for b in read('two_a40')], [(40, 100)])
        self.assertEqual([(b['upper'], b['lower']) for b in read('one_b5')], [(None, 5)])
        self.assertFalse(rules.readable(read('video_a')))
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


if __name__ == '__main__':
    unittest.main()
