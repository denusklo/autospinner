"""Work order 120: the bridge through its HTTP interface. No recordings, no device, no adb: the frames are the fixtures of the tools (a gallery board, HP bars, two GO/END boards) on a grey
picture. The planner, the gate (drag.execute_plan) and the wave rules are the real ones; only the text reading of the screen (turn.scan, OCR) is a stand-in, because no fixture has a HUD."""
import contextlib
import http.client
import json
from pathlib import Path
import re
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
import touch_profile  # noqa: E402
import turn  # noqa: E402

FIX = seam.SCRIPTS / 'fixtures'
PLAIN = cv2.imread(str(FIX / 'turn-plain.png'))
SCREEN = dict(warnings=[], result=False, dialog=[], buttons=[], transition=False, hp=(900, 1000), enemy_cd=None, cd_complete=False)
OPENED, WATCH = [], [False]
sys.addaudithook(lambda event, args: OPENED.append(str(args[0])) if WATCH[0] and event in ('open', 'os.listdir', 'os.scandir') and args else None)


def other_board(shift=1):
    """The gallery board with its rows moved: every cell shows a rune, most of them another one."""
    return np.roll(PLAIN, 90 * shift, axis=0)


def frame(board=PLAIN, bars='one_b5', mark=0, art=45):
    """Raw bytes of a frame: BOARD, the HP bars of the fixture BARS (None: no bar), MARK = a value in the HUD that makes the bytes of two captures differ, ART = the enemy picture."""
    out = np.full((1170, 540, 3), 45, np.uint8)
    out[150:420] = art
    if bars:
        out[424:458, 88:456] = cv2.imread(str(FIX / 'wo117' / f'bars-{bars}.png'))
    out[0, 0] = mark
    out[620:1070] = board
    return cv2.cvtColor(out, cv2.COLOR_BGR2RGB).tobytes()


def filled(percent):
    """Raw bytes of a frame with one HP bar at PERCENT (the full bar of the fixture with its right part empty)."""
    out = drag.raw_frame(frame(bars='one_a100', mark=percent)).copy()
    (x0, x1, _), = enemy.hp_bars(out)
    out[447:451, x0 + round((x1 - x0) * percent / 100):x1] = (12, 13, 12)
    return out


def raw(image, board=None, mark=None):
    image = image.copy()
    if board is not None:
        image[620:1070] = board
    if mark is not None:
        image[0, 0] = mark
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes()


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.service = replay_client.Service(Path(cls.tmp.name), warm=False, search=('--search-ms=0', '--search-states=20000'))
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
        when, board = self.session.move['seen']
        self.session.move['seen'] = (when - 1.5, board)
        return self.app.result(plan, picture)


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
        small = drag.raw_frame(frame())
        native = cv2.resize(small, (1080, 2340), interpolation=cv2.INTER_NEAREST)
        shot = seam.SCREENCAP + cv2.cvtColor(native, cv2.COLOR_BGR2RGBA).tobytes()
        for kind, data in (('raw', frame()), ('png540', self.png(small)), ('png1080', self.png(native)), ('screencap', shot)):
            pixels, image, found = seam.decode(data)
            self.assertEqual((found, pixels == frame(), np.array_equal(image, small)), (kind, True, True))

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
        answer = self.app.confirm(plan['plan'], lambda: frame(mark=9))
        self.assertTrue(answer['go'])
        self.assertEqual((answer['path'], answer['touch']), (plan['path'], plan['touch']))
        self.assertEqual(plan['touch']['profile'], 'fast-hold')
        self.assertTrue(0 < answer['touch_within_ms'] <= 3000 and abs(answer['touch_within_ms'] + answer['age_ms'] - 3000) <= 2)
        self.assertEqual(self.app.confirm(plan['plan'], lambda: frame(mark=9))['refused']['code'], 'plan_gone')   # one GO for each plan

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
        self.assertEqual(self.app.confirm(plan, lambda: frame(mark=9))['refused']['code'], 'plan_gone')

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
        self.refuse(frame(), 'capture_too_old', 'fresh_frame')

    def test_a_stale_frame_by_the_clock_of_the_service(self):
        """The real limit of drag.send_once with the time since the ticket: the ticket is made 3 s older."""
        plan = self.start_plan()

        def late():
            ticket, when = self.session.plan['ticket']
            self.session.plan['ticket'] = ticket, when - 3.0
            return frame(mark=9)
        for _ in range(core.TRIES - 1):
            answer = self.app.confirm(plan, late)
            self.assertEqual((answer['refused']['code'], answer['refused']['again']), ('capture_too_old', 'fresh_frame'))
            self.assertRegex(answer['refused']['text'], 'exceeds 3.0 s')
        self.assertEqual(self.app.confirm(plan, late)['refused']['again'], 'new_plan')   # the fifth live frame is the last one
        self.assertEqual(self.app.confirm(plan, lambda: frame(mark=9))['refused']['code'], 'plan_gone')

    def test_a_late_frame_does_not_end_the_plan(self):
        plan = self.start_plan()
        self.assertEqual(self.app.confirm(plan, lambda: frame(mark=9), captured_ms_ago=60000)['refused']['code'], 'capture_too_old')   # older than its ticket, by the stopwatch of the phone
        self.assertTrue(self.app.confirm(plan, lambda: frame(mark=9))['go'])

    def test_the_ticket(self):
        plan = self.start_plan()
        body = dict(plan=plan, device=replay_client.DEVICE, captured_ms_ago=0)
        self.assertEqual(self.app.post('confirm', dict(body, ticket='0' * 16), [frame(mark=9)])['refused']['code'], 'ticket')
        ticket = self.app.post('ticket', dict(plan=plan))['ticket']
        self.app.post('ticket', dict(plan=plan))   # a newer one: the old one is dead
        self.assertEqual(self.app.post('confirm', dict(body, ticket=ticket), [frame(mark=9)])['refused']['code'], 'ticket')

    def test_the_ticket_keeps_the_settle_time(self):
        plan = self.start_plan()
        self.session.plan['received'] = time.monotonic() - 0.5
        began = time.monotonic()
        self.app.post('ticket', dict(plan=plan))
        self.assertGreaterEqual(time.monotonic() - began, 0.25)

    def test_a_plan_expires(self):
        plan = self.start_plan()
        self.session.plan['call']['expires'] -= 200
        self.assertEqual(self.app.confirm(plan, lambda: frame(mark=9))['refused']['code'], 'plan_expired')

    def test_go_and_end_marks(self):
        board = lambda name: cv2.imread(str(seam.ROOT / 'phone/tools/fixtures/goend-108' / f'{name}.png'))   # noqa: E731
        a, b = board('free-b28-a'), board('free-b28-b')
        self.app.start()
        self.assertEqual(self.app.plan(frame(a))['need']['frames'], 5)
        plan = self.app.plan(*(frame(x, mark=i) for i, x in enumerate((a, b, a, b, a))))
        self.assertEqual((plan['path'][0], plan['path'][-1]), ('0,0', '5,4'))
        self.assertIn(dict(rule='--start', value='0,0', source='read from the frame'), plan['rules'])
        self.assertTrue(self.app.confirm(plan['plan'], lambda: frame(b, mark=9))['go'])
        plan = self.app.plan(*(frame(x, mark=i) for i, x in enumerate((a, b, a, b, a))), wave_step=dict(step='same'))
        self.assertEqual(self.app.confirm(plan['plan'], lambda: frame(PLAIN, mark=9))['refused']['code'], 'board_changed')

    def test_another_plan_for_the_same_board(self):
        self.app.start(flags={'--first-combos': '3+'})
        plans = [self.app.plan(frame())]
        for _ in range(3):
            plans.append(self.app.plan(frame=plans[0]['frame_ids'][0], exclude=[p['plan'] for p in plans]))
            self.assertIn('plan', plans[-1], plans[-1])
            self.assertGreaterEqual(plans[-1]['first_batch']['combos'], 3)
        self.assertEqual(len({p['path'][-1] for p in plans}), 4)
        self.assertIn(dict(rule='--no-end-cell', value='+'.join(p['path'][-1] for p in plans[:3]), source='another plan: not the end cell of an earlier one'), plans[3]['rules'])
        self.assertTrue(self.app.confirm(plans[-1]['plan'], lambda: frame(mark=9))['go'])   # the gate is the same

    def test_no_other_plan_keeps_the_earlier_one(self):
        self.app.start(flags={'--first-combos': '3+', '--end': '0,0'})
        plan = self.app.plan(frame())
        self.assertIn('plan', plan, plan)
        self.assertEqual(self.app.plan(frame=plan['frame_ids'][0], exclude=[plan['plan']])['refused']['code'], 'no_alternative')
        self.assertTrue(self.app.confirm(plan['plan'], lambda: frame(mark=9))['go'])

    def test_another_plan_needs_an_earlier_one_of_this_board(self):
        self.app.start(flags={'--first-combos': '3+'})
        plan = self.app.plan(frame())['plan']
        self.assertEqual(self.app.plan(frame(other_board()), exclude=[plan])['refused']['code'], 'plan_gone')
        self.assertEqual(self.app.plan(frame(), exclude=['0' * 16])['refused']['code'], 'plan_gone')
        self.auto()
        plan = self.app.plan(raw(filled(80)))['plan']
        self.assertEqual(self.app.plan(raw(filled(80)), exclude=[plan])['refused']['code'], 'preview_only')

    def test_a_second_search_when_the_short_one_finds_nothing(self):
        self.app.start(flags={'--first-combos': '9+'})
        with patch.object(self.bridge, 'search', ['--search-ms=0', '--search-states=1']), patch.object(self.bridge, 'full', ['--search-ms=0', '--search-states=2']):
            self.assertEqual(self.app.plan(frame())['refused']['code'], 'no_plan')
        self.assertTrue((self.session.folder / 't002.log').is_file())
        self.assertIn('--search-states=2', self.bridge.seam.pool.last_search)

    def test_the_run_folder_can_be_replayed_and_has_no_token(self):
        plan = self.go(frame(), frame(mark=9)) if self.app.start(flags={'--first-combos': '3+'}) is None else None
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
            self.assertTrue(self.app.confirm(plan, lambda: frame(mark=9))['go'])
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
        self.assertTrue(self.app.confirm(plan, lambda: frame(mark=9))['go'])


class AutoWave(Http):
    def played(self, after):
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80), mark=9))
        return plan, self.after(plan, after)

    def test_same_wave_and_a_lower_bar_go_on_with_the_result_frame(self):
        plan, answer = self.played(raw(filled(60), other_board()))
        self.assertEqual((answer['wave'], answer['sub_wave'], answer['settled'], answer['auto']), ('same', 'same', True, dict(may_continue=True, reason=None)), answer)
        following = self.app.plan(frame=answer['frame_ids'][0])
        self.assertIn('plan', following, following)
        self.assertNotEqual(following['plan'], plan)
        self.assertEqual(self.app.confirm(following['plan'], lambda: raw(filled(60), other_board()))['refused']['code'], 'capture_too_old')   # the same bytes: no fresh frame

    def stopped(self, answer):
        self.assertFalse(answer['auto']['may_continue'], answer)
        self.assertEqual(self.app.plan(raw(filled(60), other_board()))['refused']['code'], 'wave_step' if answer.get('wave') == 'changed' else 'auto_stopped')
        self.assertIn('plan', self.app.plan(raw(filled(60), other_board()), wave_step=dict(step='next', icon_read=self.session.icon_now)))   # the step of the user starts it again
        return answer

    def test_a_changed_wave_stops(self):
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80), mark=9))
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

    def test_a_board_that_did_not_change_stops(self):
        _, answer = self.played(raw(filled(60)))
        self.assertIn('did not change', answer['auto']['reason'])

    def test_the_text_of_the_screen_stops_the_next_plan(self):
        for screen, why in ((dict(hp=(300, 1000)), 'below 35 percent'), (dict(hp=None), 'no battle screen'), (dict(dialog=['ok']), 'no battle screen'), (dict(transition=True), 'no battle screen')):
            with self.subTest(why):
                type(self).screen = {}
                self.auto()
                plan = self.go(raw(filled(80)), raw(filled(80), mark=9))
                type(self).screen = screen
                self.assertTrue(self.after(plan, raw(filled(60), other_board()))['auto']['may_continue'])
                refused = self.app.plan(raw(filled(60), other_board(), mark=3))['refused']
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
        self.assertEqual(self.app.confirm(plan, lambda: raw(filled(95), mark=9))['refused']['code'], 'wave_not_same')

    def test_no_plan_before_the_result(self):
        self.auto()
        self.go(raw(filled(80)), raw(filled(80), mark=9))
        self.assertEqual(self.app.plan(raw(filled(60), other_board()))['refused']['code'], 'result_missing')

    def test_an_icon_that_the_flags_do_not_cover_stops(self):
        self.app.start(mode='auto-wave')
        self.assertEqual(self.app.plan(raw(filled(80)))['refused']['code'], 'enemy_rule')

    def test_flags_of_one_turn_are_refused(self):
        self.auto()
        self.assertEqual(self.app.plan(raw(filled(80)), flags={'--first-combos': '3+'})['refused']['code'], 'auto_flags')

    def test_not_sent_and_uncertain(self):
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80), mark=9))
        self.assertFalse(self.app.result(plan, None, touch='not_sent')['auto']['may_continue'])
        self.auto()
        plan = self.go(raw(filled(80)), raw(filled(80), mark=9))
        self.app.result(plan, raw(filled(60), other_board()), touch='uncertain')
        when, board = self.session.move['seen']
        self.session.move['seen'] = (when - 1.5, board)
        self.assertIn('not sure', self.app.result(plan, raw(filled(60), other_board()), touch='uncertain')['auto']['reason'])

    def test_a_fault_of_the_service_is_no_go(self):
        self.auto()
        plan = self.app.plan(raw(filled(80)))['plan']
        with patch.object(self.bridge.seam, 'execute', side_effect=RuntimeError('fault')), contextlib.redirect_stderr(None):
            with self.assertRaisesRegex(ValueError, '^500 '):
                self.app.confirm(plan, lambda: raw(filled(80), mark=9))
        self.assertEqual(self.app.plan(raw(filled(80)))['refused']['code'], 'auto_stopped')


class Preview(Http):
    def test_a_plan_without_a_result_judges_its_own_frame(self):
        self.app.start()
        self.go(raw(filled(80)), raw(filled(80), mark=9))
        self.assertEqual(self.app.plan(frame(other_board(), bars='one_a100', art=200))['refused']['code'], 'wave_step')
        self.assertIn('plan', self.app.plan(frame(other_board(), bars='one_a100', art=200), wave_step=dict(step='next')))
        self.assertEqual(self.session.wave, 2)

    def test_the_arena_rule_that_a_new_defender_is_read(self):
        """spin_one refuses an arena move after a wave change until the operator named the defender; a plan alone never counts as a move."""
        self.app.start(arena=True, defender='unlisted', flags={'--first-combos': '3+'})
        for _ in range(2):
            plan = self.app.plan(raw(filled(80)))
            self.assertIn('plan', plan, plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: raw(filled(80), mark=9))['go'])
        self.after(plan['plan'], raw(filled(60), other_board()))
        self.assertIn('plan', self.app.plan(raw(filled(60), other_board())))
        plan = self.go(raw(filled(60), other_board()), raw(filled(60), other_board(), mark=9))
        self.assertEqual(self.after(plan, frame(bars=None))['wave'], 'unknown')
        self.assertEqual(self.app.plan(frame(bars=None))['refused']['code'], 'read_defender')
        self.assertIn('plan', self.app.plan(frame(bars=None), wave_step=dict(step='next', defender='unlisted')))

    def test_never_the_same_move_again(self):
        self.app.start(flags={'--first-combos': '3+'})
        plan = self.go(raw(filled(80)), raw(filled(80), mark=9))
        self.after(plan, raw(filled(80)))
        self.assertEqual(self.app.plan(raw(filled(80)))['refused']['code'], 'same_move')

    def test_only_the_last_settled_frame_has_a_name(self):
        self.app.start()
        self.assertEqual(self.app.plan(frame='f1')['refused']['code'], 'frame_gone')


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
