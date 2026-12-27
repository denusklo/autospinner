"""Work order 122 through the HTTP interface: time stamps, packed frames and differences, "same pixels, same verdict", the readings beside the search. No recordings, no device: the frames of test_bridge.py."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as base  # noqa: E402
import core  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import frames as frame_heads  # noqa: E402
import gate_area  # noqa: E402
import memory  # noqa: E402
import numpy as np  # noqa: E402
import replay_client  # noqa: E402
import seam  # noqa: E402
import special_cells  # noqa: E402
import test_gate_area as area  # noqa: E402
import wire_table  # noqa: E402

RULES = {'--first-combos': '3+'}
frame, taken = base.frame, replay_client.taken   # taken(data, stamp): a capture with its own time stamp


def changed(data, row, column=5):
    """The raw bytes DATA with one other pixel."""
    out = bytearray(data)
    out[(540 * row + column) * 3] ^= 1
    return bytes(out)


class Stamped(base.Http):
    """An app that sends the format and the time stamp of each capture, in a session with a rule."""

    def setUp(self):
        super().setUp()
        self.app.start(flags=RULES)

    def bare(self):
        """The app of order 120: a frame is a number of bytes, without a format and a stamp."""
        self.app.stamps = False
        self.app.start(flags=RULES)

    def code(self, answer):
        return (answer.get('refused') or {}).get('code', 'go' if answer.get('go') else 'plan' if 'plan' in answer else None)

    def raw_post(self, name, body, entry, data):
        """A request with a hand-made head of its one frame."""
        return self.app.send(name, dict(body, session=self.app.session, frames=[dict(dict(bytes=len(data), format='recorder', stamp=self.clock.stamp()), **entry)]), [data])

    def plan_with(self, entry, data):
        return self.raw_post('plan', dict(device=replay_client.DEVICE), entry, data)


class Heads(Stamped):
    def test_heads_that_are_not_valid(self):
        data, good = frame(), dict(stamp=5, format='recorder')
        for entry in (dict(stamp=0), dict(stamp='5'), dict(stamp=1.5), dict(stamp=2 ** 63), dict(stamp=None), dict(format='raw'), dict(format=None), dict(packed=1), dict(packed=True), dict(sha256='0' * 64), dict(base='f1'),
                      dict(packed=True, sha256='x' * 64), dict(packed=True, sha256='0' * 64, base='../f1'), dict(packed=True, sha256='0' * 64, base=1), dict(format='png', packed=True, sha256='0' * 64), dict(path='x'),
                      dict(bytes=0), dict(bytes=-1), dict(bytes=True), dict(bytes=len(data) - 1)):
            with self.subTest(entry), self.assertRaisesRegex(ValueError, '^400 '):
                self.plan_with(dict(good, **entry), data)
        with self.assertRaisesRegex(ValueError, '^400 '):
            self.app.send('plan', dict(session=self.app.session, device=replay_client.DEVICE, frames=['x']), [data])

    def test_the_format_must_be_the_one_of_the_bytes(self):
        data = frame()
        png = cv2.imencode('.png', drag.raw_frame(data))[1].tobytes()
        self.assertEqual(self.code(self.plan_with(dict(format='screencap'), data)), 'bad_frame')
        self.assertEqual(self.code(self.plan_with(dict(format='png'), frame())), 'bad_frame')
        self.assertEqual(self.code(self.plan_with(dict(format='recorder'), png)), 'bad_frame')   # (the pixels came before, in a refused request: a new capture of them all the same, by its time stamp)
        self.assertEqual(self.code(self.plan_with(dict(format='png'), cv2.imencode('.png', drag.raw_frame(frame()))[1].tobytes())), 'format_refused')   # readable, but not `recorder`
        self.assertEqual(self.code(self.plan_with(dict(format='recorder'), frame())), 'plan')

    def native(self, data):
        image = cv2.resize(drag.raw_frame(data), (1080, 2340), interpolation=cv2.INTER_NEAREST)
        return seam.SCREENCAP + cv2.cvtColor(image, cv2.COLOR_BGR2RGBA).tobytes()

    def confirm_with(self, entry, data):
        plan = self.app.plan(frame())['plan']
        ticket = self.app.post('ticket', dict(plan=plan))['ticket']
        return self.raw_post('confirm', dict(plan=plan, ticket=ticket, device=replay_client.DEVICE, captured_ms_ago=0), entry, data)

    def test_a_plan_and_a_go_need_the_format_recorder(self):
        """Every other frame can have the scaling of the 2x2 average: the readers are not proven on it (reduced_table.py)."""
        self.assertFalse(core.ACCEPT_2X2)
        png = lambda image: cv2.imencode('.png', image)[1].tobytes()   # noqa: E731
        for entry, make in ((dict(format='reduced'), frame), (dict(format='screencap'), lambda: self.native(frame())), (dict(format='png'), lambda: png(cv2.resize(drag.raw_frame(frame()), (1080, 2340), interpolation=cv2.INTER_NEAREST))),
                            (dict(format='png'), lambda: png(drag.raw_frame(frame())))):
            with self.subTest(entry):
                answer = self.plan_with(entry, make())
                self.assertEqual((self.code(answer), answer['refused']['again']), ('format_refused', 'look'))
                answer = self.confirm_with(entry, make())
                self.assertEqual((answer['go'], self.code(answer)), (False, 'format_refused'))

    def test_a_frame_without_a_format_gets_no_plan_and_no_go(self):
        """Review 122: a frame as a bare size, the form of order 120. Nobody says how it was made smaller."""
        for make in (frame, lambda: self.native(frame())):
            self.bare()
            answer = self.app.plan(make())
            self.assertEqual((self.code(answer), answer['refused']['again']), ('format_refused', 'look'))
            self.assertIn('has no format', answer['refused']['text'])
        self.assertEqual(self.code(self.app.plan(frame(), frame())), 'format_refused')
        self.app.stamps = True
        self.app.start(flags=RULES)
        plan = self.app.plan(frame())['plan']
        self.app.stamps = False
        self.assertEqual(self.code(self.app.confirm(plan, frame)), 'no_stamp')   # after a plan the missing time stamp is found first
        self.session.stamp = None   # and without that rule
        answer = self.app.confirm(plan, frame)
        self.assertEqual((answer['go'], self.code(answer), answer['refused']['again']), (False, 'format_refused', 'look'))
        self.app.stamps = True
        self.assertEqual(self.code(self.app.confirm(plan, frame)), 'plan_gone')

    def test_a_read_needs_the_format_recorder(self):
        """Issue #107: one rule for a plan, a confirm and a read. The frame of a read is the one that auto-wave compares with the next picture. A refused read changes nothing."""
        body, picture = dict(step='same', defender='unlisted', device=replay_client.DEVICE), lambda: frame(arena=True)
        png = lambda image: cv2.imencode('.png', image)[1].tobytes()   # noqa: E731
        for entry, make, read in ((dict(format='recorder'), picture, True), (dict(format='reduced'), picture, False), (dict(format='screencap'), lambda: self.native(picture()), False), (dict(format='png'), lambda: png(drag.raw_frame(picture())), False),
                                  (dict(format='png'), lambda: png(cv2.resize(drag.raw_frame(picture()), (1080, 2340), interpolation=cv2.INTER_NEAREST)), False)):
            with self.subTest(entry):
                self.app.start(flags=RULES)
                answer = self.raw_post('session/wave', body, entry, make())
                self.assertEqual(('read' in answer, self.code(answer), self.session.read, self.session.last is not None), (True, None, True, True) if read else (False, 'format_refused', False, False), answer)
                self.assertEqual(self.code(self.app.plan(picture())), 'plan' if read else 'read_defender')
        self.bare()   # a bare size: the first frame of a session, and then after one with a stamp
        self.assertEqual((self.code(self.app.read(picture())), self.session.read), ('format_refused', False))
        self.app.stamps = True
        self.assertIn('read', self.app.read(picture()))
        self.app.stamps = False
        self.assertEqual(self.code(self.app.read(picture())), 'no_stamp')

    def test_a_bare_size_never_comes_to_a_result(self):
        """Issue #107: a result follows a plan, and a plan needs a frame with a time stamp."""
        plan = self.go(base.raw(base.filled(80)), base.raw(base.filled(80)))
        self.app.stamps = False
        self.assertEqual(self.code(self.app.result(plan, base.raw(base.filled(60), base.other_board()))), 'no_stamp')

    def test_a_result_without_a_format_is_no_planning_frame(self):
        """The judgement of a move does not look at the format (no request comes there with a bare size: the test above). The ID of such a frame does not make it a planning frame."""
        plan = self.go(base.raw(base.filled(80)), base.raw(base.filled(80)))
        self.app.stamps, self.session.stamp = False, None
        after = base.raw(base.filled(60), base.other_board())
        self.assertFalse(self.app.result(plan, after)['settled'])
        self.clock.forward(1.5)
        answer = self.app.result(plan, base.again(after))
        self.assertEqual((answer['wave'], answer['settled']), ('same', True), answer)
        self.assertEqual(self.code(self.app.plan(frame=answer['frame_ids'][0])), 'format_refused')

    def test_a_native_result_is_no_planning_frame(self):
        plan = self.go(base.raw(base.filled(80)), base.raw(base.filled(80)))
        answer = self.after_native(plan)
        self.assertEqual((answer['wave'], answer['settled']), ('same', True), answer)
        self.assertEqual(self.code(self.app.plan(frame=answer['frame_ids'][0])), 'format_refused')

    def after_native(self, plan):
        first = self.app.result(plan, self.native(base.raw(base.filled(60), base.other_board())))
        self.assertFalse(first['settled'], first)
        self.clock.forward(1.5)
        return self.app.result(plan, self.native(base.raw(base.filled(60), base.other_board())))

    def test_the_switch(self):
        with patch.object(core, 'ACCEPT_2X2', True):   # when the owner accepts a table: one scaling for one plan
            plan = self.plan_with(dict(format='reduced'), frame())['plan']
            self.assertEqual(self.code(self.app.confirm(plan, frame)), 'bad_frame')   # this one is from the recorder
            self.assertEqual(self.code(self.app.confirm(plan, lambda: self.native(frame()))), 'go')
            self.bare()   # a frame without a format is refused also then
            self.assertEqual(self.code(self.app.plan(frame())), 'format_refused')


class Stamps(Stamped):
    def test_a_time_stamp_counts_once_and_never_goes_back(self):
        one = taken(frame(), self.clock.stamp())
        self.assertEqual(self.code(self.app.plan(one)), 'plan')
        for stamp in (one.stamp, one.stamp - 1, 1):   # another picture with the stamp of an earlier capture, or an older one
            self.assertEqual(self.code(self.app.plan(taken(frame(), stamp))), 'old_frame')
        plan = self.app.plan(frame())['plan']
        self.assertEqual(self.code(self.app.confirm(plan, lambda: taken(frame(), one.stamp))), 'old_frame')
        self.assertEqual(self.code(self.app.confirm(plan, frame)), 'go')

    def test_the_same_picture_with_a_newer_stamp_is_a_new_capture(self):
        """Work order 176: on a screen on which nothing moves. Until then it was `old_frame` (the stricter option of order 122), and a still board could not be played."""
        one = taken(frame(), self.clock.stamp())
        self.app.plan(one)
        for stamp, code in ((one.stamp, 'old_frame'), (one.stamp - 1, 'old_frame'), (self.clock.stamp(), 'plan')):
            self.assertEqual(self.code(self.app.plan(taken(one, stamp))), code)
        self.assertEqual(self.code(self.app.plan(one)), 'old_frame')   # and the first capture stays an old one

    def test_a_stamp_of_a_refused_frame_counts(self):
        stamp = self.clock.stamp()
        self.assertEqual(self.code(self.app.plan(taken(b'no frame', stamp))), 'bad_frame')
        self.assertEqual(self.code(self.app.plan(taken(frame(), stamp))), 'old_frame')

    def test_no_way_back_to_frames_without_a_stamp(self):
        self.app.plan(frame())
        self.app.stamps = False
        self.assertEqual(self.code(self.app.plan(frame())), 'no_stamp')
        self.app.start(flags=RULES)   # a session that never had one
        self.assertEqual(self.code(self.app.plan(frame())), 'format_refused')

    def test_an_old_picture_with_its_true_stamp_and_a_false_age(self):
        """Review 120 round 2, the open case: a picture from before the ticket that the session never saw, and the phone says that it is new."""
        plan = self.app.plan(frame())['plan']
        old = taken(frame(), self.clock.stamp())   # captured now, 0.8 s and more before the ticket comes
        self.clock.forward(0.9)
        answer = self.app.confirm(plan, lambda: old, captured_ms_ago=0)
        self.assertEqual((answer['go'], self.code(answer), answer['refused']['again']), (False, 'capture_too_old', 'fresh_frame'))
        self.assertIn('before its ticket', answer['refused']['text'])
        self.assertEqual(self.code(self.app.confirm(plan, frame)), 'go')

    def test_a_result_settles_by_the_captures_too(self):
        plan = self.go(base.raw(base.filled(80)), base.raw(base.filled(80)))
        after = [taken(base.raw(base.filled(60), base.other_board()), self.clock.stamp()) for _ in range(2)]   # two captures from the same moment, sent one second apart
        self.assertFalse(self.app.result(plan, after[0])['settled'])
        self.clock.forward(1.5)
        self.assertFalse(self.app.result(plan, after[1])['settled'])
        late = taken(base.raw(base.filled(60), base.other_board()), after[1].stamp + 2_000_000_000)
        self.assertTrue(self.app.result(plan, late)['settled'])


class Differences(Stamped):
    def setUp(self):
        super().setUp()
        self.app.pack = True

    def test_a_whole_turn_with_differences(self):
        one, two = frame(), frame()
        answer = self.app.plan(one)
        self.assertLess(self.app.wire, len(one))
        self.assertEqual(self.code(self.app.confirm(answer['plan'], lambda: two)), 'go')
        self.assertLess(self.app.wire, 20_000)
        gate, = self.session.folder.glob('drag-gate-*.raw')
        self.assertEqual(gate.read_bytes(), two)   # byte for byte
        row = json.loads((self.session.folder / 'bridge.jsonl').read_text(encoding='utf-8').splitlines()[-1])
        self.assertEqual((row['frames'][0]['base'], row['frames'][0]['sha256']), ('f1', sha256(two).hexdigest()[:16]))

    def packed(self, data, against, **entry):
        return dict(dict(packed=True, sha256=sha256(data).hexdigest()), **entry), frame_heads.pack(data, against)

    def test_a_wrong_base_or_hash_is_refused(self):
        one, two, three = frame(), frame(base.other_board()), frame()
        self.assertEqual(self.app.plan(one)['frame_ids'], ['f1'])
        self.assertEqual(self.app.plan(two)['frame_ids'], ['f2'])
        for what, code, (entry, data) in (
                ('a base that never was', 'base_gone', self.packed(three, one, base='f9')), ('a difference to f1, named f2', 'bad_frame', self.packed(three, one, base='f2')), ('a difference without its base', 'bad_frame', self.packed(three, one)),
                ('a whole frame with a base', 'bad_frame', self.packed(three, None, base='f1')), ('another hash', 'bad_frame', self.packed(three, one, base='f1', sha256=sha256(one).hexdigest()))):
            with self.subTest(what):
                answer = self.plan_with(entry, data)
                self.assertEqual((self.code(answer), answer['refused']['again']), (code, 'fresh_frame'))
        self.assertEqual(self.code(self.plan_with(*self.packed(three, one, base='f1'))), 'plan')

    def test_broken_streams(self):
        one = frame()
        good = frame_heads.pack(one)
        entry = dict(packed=True, sha256=sha256(one).hexdigest())
        bomb = zlib.compress(bytes(200_000_000), 9)
        for what, data in (('cut', good[:-20]), ('more bytes', good + b'x'), ('no stream', b'hello'), ('a shorter frame', zlib.compress(one[:-1])), ('a longer frame', zlib.compress(one + b'x')), ('a bomb', bomb)):
            with self.subTest(what):
                self.assertEqual(self.code(self.plan_with(entry, data)), 'bad_frame')
        self.assertEqual(self.code(self.plan_with(entry, good)), 'plan')

    def test_an_empty_difference(self):
        """The app sends a screen on which nothing moved so (8 KB, 2026-12-27). It is a new capture when its time stamp is newer (work order 176), and no new one with the stamp of the frame before."""
        one = taken(frame(), self.clock.stamp())
        self.app.plan(one)
        entry, data = self.packed(one, one, base='f1')
        self.assertLess(len(data), 10_000)
        self.assertEqual(self.code(self.plan_with(dict(entry, stamp=one.stamp), data)), 'old_frame')
        self.assertEqual(self.code(self.plan_with(entry, data)), 'plan')

    def test_only_the_last_frames_are_bases(self):
        first = frame()
        self.app.plan(first)
        for _ in range(core.BASES):
            self.app.read(frame(), step='same')
        self.assertEqual(list(self.session.bases), [f'f{n}' for n in range(2, 2 + core.BASES)])
        self.assertEqual(self.code(self.plan_with(*self.packed(frame(), first, base='f1'))), 'base_gone')
        self.app.start(flags=RULES)   # a new session has no base
        self.assertEqual(self.code(self.plan_with(*self.packed(frame(), first, base='f5'))), 'base_gone')

    def test_native_frames_too(self):
        """Not for a plan or a read (Heads), but a result may be native."""
        plan, frames = self.go(frame(), frame()), [Heads.native(self, frame(base.other_board())) for _ in range(2)]
        for wanted, data in zip((2_000_000, 100_000), frames):
            self.assertNotIn('refused', self.app.result(plan, data))
            self.assertLess(self.app.wire, wanted)
        self.assertEqual(list(self.session.bases.values())[-2:], frames)


class SamePixels(Stamped):
    def confirm(self, live, between=lambda: None, planning=None):
        """(answer, how often the board was judged) for the frame LIVE after a plan on PLANNING."""
        plan = self.app.plan(planning or frame())
        self.assertIn('plan', plan, plan)
        between()
        judged, real = [], special_cells.PreTouch.known_marks
        with patch.object(special_cells.PreTouch, 'known_marks', lambda pre, *a: judged.append(1) or real(pre, *a)):
            answer = self.app.confirm(plan['plan'], live)
        return answer, len(judged)

    def test_the_answer_for_the_planning_frame_is_used_again(self):
        answer, judged = self.confirm(lambda: frame(art=200))   # the enemy moved
        self.assertEqual((self.code(answer), answer['same_pixels'], judged), ('go', True, 0), answer)

    def test_one_other_pixel_that_the_check_reads(self):
        for row in (gate_area.READ[0], gate_area.READ[1] - 1):   # outside the 450 rows that must be equal anyway
            answer, judged = self.confirm(lambda: changed(frame(), row))
            self.assertEqual((self.code(answer), answer['same_pixels'], judged), ('go', False, 1), row)
        answer, judged = self.confirm(lambda: changed(frame(), 700))
        self.assertEqual((self.code(answer), judged), ('board_changed', 0))

    def test_the_other_checks_still_run(self):
        ran, real = [], special_cells.PreTouch._buoy
        with patch.object(special_cells.PreTouch, '_buoy', lambda pre, live: ran.append(1) or real(pre, live)):
            plan = self.app.plan(frame())['plan']
            ran.clear()
            self.assertTrue(self.app.confirm(plan, frame)['same_pixels'])
        self.assertEqual(len(ran), 1)
        with patch.object(special_cells.PreTouch, '_buoy', side_effect=[None, None, special_cells.Refused('Rune state x: a mark of the portrait. No touch.')]):   # planning frame, the same check on it, live frame
            plan = self.app.plan(frame())['plan']
            self.assertFalse(self.app.confirm(plan, frame)['go'])
        plan = self.app.plan(frame())['plan']

        def late():
            self.clock.forward(3.01)
            return taken(frame(), self.clock.stamp())   # its time stamp is not the matter here
        answer = self.app.confirm(plan, late)
        self.assertEqual(self.code(answer), 'capture_too_old')
        self.assertRegex(answer['refused']['text'], 'exceeds 3.0 s')
        self.clock.forward(180)
        self.assertEqual(self.code(self.app.confirm(plan, frame)), 'plan_expired')

    def test_not_when_the_planning_frame_did_not_pass_the_same_check(self):
        answer, judged = self.confirm(frame, between=lambda: self.session.plan['call'].update(passed=False))
        self.assertEqual((self.code(answer), answer['same_pixels'], judged), ('go', False, 1))

    def test_not_after_a_new_answer_of_the_user(self):
        import known_states
        review = Path(self.tmp.name) / 'review'
        review.mkdir(exist_ok=True)
        with patch.object(known_states, 'REVIEW', review):
            answer, judged = self.confirm(frame, between=lambda: (review / 'labels.csv').write_text('', encoding='utf-8'))
        self.assertEqual((self.code(answer), answer['same_pixels'], judged), ('go', False, 2))   # the planning frame and the live frame

    def test_the_outline_decision_of_the_plan_holds_at_the_confirm(self):
        """spin_one.py ends it with its move; the confirm is later, and the live frame must be read as the planning frame was."""
        seen, real = [], special_cells.PreTouch.known_marks
        with patch.object(special_cells.PreTouch, 'known_marks', lambda pre, *a: seen.append(special_cells.OUTLINE_IGNORED) or real(pre, *a)):
            plan = self.app.plan(frame())['plan']
            decision = self.session.plan['call']['outline'] = object()
            self.assertEqual(self.code(self.app.confirm(plan, lambda: changed(frame(), gate_area.READ[0]))), 'go')
        self.assertEqual(seen, [None, None, decision])   # the planning frame, the check of a live frame on it, the live frame
        self.assertIsNone(special_cells.OUTLINE_IGNORED)

    def test_go_and_end_marks_are_always_judged(self):
        a, b = (cv2.imread(str(area.BOARDS['go_end'].with_name(f'free-b28-{x}.png'))) for x in 'ab')
        self.app.start()
        plan = self.app.plan(*(frame(x) for x in (a, b, a, b, a)))
        answer = self.app.confirm(plan['plan'], lambda: frame(b))
        self.assertEqual((self.code(answer), answer['same_pixels']), ('go', False))


class ForTheApp(Stamped):
    def test_each_refusal_has_a_short_text_for_the_phone(self):
        source = Path(core.__file__).read_text(encoding='utf-8')
        codes = set(re.findall(r"Refusal\('([a-z_]+)'", source)) | {code for _, code, _ in core.TEXTS}
        self.assertEqual(codes - set(core.PHONE) - set(core.phone_texts.LATER), set())   # work order 138: core.PHONE is the copy of the app; a later refusal has its text in phone_texts.LATER
        texts = [*core.PHONE.values(), *core.phone_texts.LATER.values(), core.Refusal('shocked_maybe', 'run spin.sh --x', cells=[(1, 1)]).answer()['phone'], core.Refusal('shocked_maybe', 'run spin.sh --x', cells=[]).answer()['phone']]
        for text in texts:
            self.assertLessEqual(len(text), 90, text)
            self.assertNotRegex(text, r'\.py|\.sh|--|RUN|[_{}\n]')
        answer = self.app.plan(frame(arena=True))['refused']   # over HTTP: the text of the tools names a command, the one for the phone does not
        self.assertEqual((answer['code'], answer['phone']), ('read_defender', core.PHONE['read_defender']))
        self.assertIn('status.py', answer['text'])

    def test_the_result_says_if_the_board_changed(self):
        for after, wanted in ((base.raw(base.filled(60), base.other_board()), True), (base.raw(base.filled(70)), False)):
            self.app.start(mode='preview', flags=RULES)
            plan = self.go(base.raw(base.filled(80)), base.raw(base.filled(80)))
            self.assertIsNone(self.app.result(plan, after)['board_changed'])
            self.clock.forward(1.5)
            answer = self.app.result(plan, base.again(after))
            self.assertEqual((answer['settled'], answer['board_changed'], answer['auto']), (True, wanted, None), answer)
        self.app.start(mode='preview', flags=RULES)
        plan = self.go(base.raw(base.filled(80)), base.raw(base.filled(80)))
        self.assertIs(self.app.result(plan, None, touch='not_sent')['board_changed'], False)

    def test_the_second_run_of_the_check_has_its_time(self):
        """Review 122: the check of a live frame on the planning frame was in the total time and in no stage."""
        times = self.app.plan(frame())['ms']
        self.assertGreater(times['gate_ahead'], 0)
        self.assertLessEqual(sum(v for k, v in times.items() if k != 'total'), times['total'] + 1)

    def test_the_up_event(self):
        events = self.app.plan(frame())['touch']['events']
        self.assertEqual((events[-1][1:], [len(e) for e in events].count(4)), (['u', None, None], len(events)))


class Beside(Stamped):
    """The readings of the gate check beside the search, and one reading for the same pixels: the answers of the plain sequence."""

    @staticmethod
    def plain(answer):
        return {k: v for k, v in answer.items() if k not in ('plan', 'frame_ids', 'ms', 'search')}

    def test_the_same_answers_as_in_sequence(self):
        names = ('plain', 'badges', 'enhanced', 'shields', 'skulls', 'frozen', 'brackets', 'iced', 'outline', 'go_end')
        for name in names:
            with self.subTest(name):
                board = area.picture(name)[620:1070]
                self.app.start(flags=RULES)
                beside = self.app.plan(frame(board))
                with patch.object(self.bridge.seam, '_beside', lambda _frame: None), patch.object(memory.Memory, '_ask', lambda _memory, _key, call: call()[0]):
                    self.app.start(flags=RULES)
                    sequence = self.app.plan(frame(board))
                self.assertEqual(self.plain(beside), self.plain(sequence))

    def test_a_fault_beside_the_search_changes_nothing(self):
        with patch.object(seam.marks, 'find_bloodbath', side_effect=[ValueError('beside the search'), False, False]) as asked:   # then the planning frame, and the check of a live frame on it
            self.assertIn('plan', self.app.plan(frame()))
        self.assertEqual(asked.call_count, 3)

    def test_the_memory(self):
        calls, kept = [], memory.Memory()

        def reader(picture, x=0):
            calls.append(x)
            return {'cells': {x}, 'mean': float(picture.mean())}
        once, one = kept.once(reader), np.arange(12, dtype=np.uint8).reshape(3, 4)
        for _ in range(3):   # the first answer and the remembered ones: each caller can change its own
            answer = once(one.copy())
            self.assertEqual(answer, {'cells': {0}, 'mean': 5.5})
            answer['cells'].add('changed by the caller')
        self.assertEqual(len(calls), 1)
        other = one.copy()
        other[2, 3] ^= 1
        for args in ((other,), (one, 1), (one.reshape(4, 3),), (one.astype(np.uint16),)):
            before = len(calls)
            once(*args)
            self.assertEqual(len(calls), before + 1)
        before = len(calls)
        for _ in range(2):   # an argument that has no key: always asked
            once(one, x=frozenset())
        self.assertEqual(len(calls), before + 2)
        for n in range(memory.KEPT + 5):
            once(one, n + 10)
        self.assertEqual(len(kept.answers), memory.KEPT)

    def test_a_reading_that_asked_the_saved_answers_is_not_remembered(self):
        class Examples:
            def __init__(self, distance):
                self.distance = lambda _state, _cell: distance
        import state_kinds
        read = memory.Memory().recognise(getattr(state_kinds.recognise, '__wrapped__', state_kinds.recognise))
        board = area.picture('sticky')
        said = [any(seen.state == 'sticky' and seen.confident for kinds in read(board, Examples(d)).cells.values() for seen in kinds) for d in (0.1, 9.0, 0.1)]
        self.assertEqual(said, [True, False, True])


class Rule(unittest.TestCase):
    """Work order 147 round 2: the Python copy of the rule of the app (wire_table.Phone) plays the steps of golden/base-rule.json. PackingTest.kt plays the same file with the Kotlin code."""

    def test_the_python_copy_of_the_rule_names_the_bases_of_the_shared_file(self):
        cases = json.loads((HERE / 'golden' / 'base-rule.json').read_text(encoding='utf-8'))['cases']
        self.assertGreaterEqual(len(cases), 11)
        marks = iter(range(1, 250))
        shots = lambda count: [bytes([next(marks)]) * wire_table.Phone.WHOLE for _ in range(count)]   # noqa: E731
        for case in cases:
            app = wire_table.Phone(1, 'no request')
            self.addCleanup(app.http.close)
            for n, (step, *args) in enumerate(case['steps']):
                if step == 'base':
                    self.assertEqual(app._entry(shots(1)[0])[0].get('base'), args[0], f'{case["name"]}: step {n}')
                elif step == 'lost':
                    app.lost(shots(args[0]))
                elif step == 'answered':
                    app.answered(shots(args[0]), args[1], args[2])
                else:
                    dict(start=app.started, forget=app.forget)[step]()


class Wire(Stamped):
    """Work order 147: the app sends fewer bytes (wire_table.Phone is the rule of android/.../net/Packing.kt in Python), the service says where the time went, and no age rule moved."""

    def phone(self, **fields):
        app = wire_table.Phone(self.service.server.server_port, self.service.token, clock=self.clock)
        self.addCleanup(app.http.close)
        app.start(**dict(dict(flags=RULES), **fields))
        return app

    def turn(self, app, shots):
        """Plan, confirm and two result frames; what each answer says without its IDs and times."""
        answer = app.plan(shots[0])
        said = [answer, app.confirm(answer['plan'], lambda: shots[1]), app.result(answer['plan'], shots[2])]
        self.clock.forward(1.5)
        return [wire_table.kept(a) for a in (*said, app.result(answer['plan'], shots[3]))]

    def shots(self):
        after = base.raw(base.filled(60), base.other_board())
        return base.raw(base.filled(80)), base.raw(base.filled(80)), after, base.again(after)

    def test_a_turn_with_fewer_bytes_has_the_answers_of_a_turn_with_whole_frames(self):
        app = self.phone()
        new = self.turn(app, self.shots())
        self.assertEqual([(call, ways) for call, _, ways in app.calls[1:]], [('plan', ['alone']), ('ticket', []), ('confirm', ['f1']), ('result', ['f2']), ('result', ['f3'])])
        sizes = [size for _, size, ways in app.calls[1:] if ways]
        self.assertLess(sizes[0], 1895400 // 2, sizes)   # the frames of the fixture are flat: the numbers of real frames are in the report
        self.assertLess(sizes[1], 20_000, sizes)
        self.assertEqual((new[1]['go'], new[3]['settled'], new[3]['board_changed']), (True, True, True), new)
        self.app.start(flags=RULES)   # the app of today: whole frames
        self.assertEqual(self.turn(self.app, self.shots()), new)
        self.assertGreater(self.app.wire, 1895400)

    def test_the_app_names_a_base_only_while_the_service_has_it(self):
        """What the service keeps (the last 4 frames that it read) against what the rule of the app assumes: with every frame of a refused request, and after 5 live frames of one plan."""
        app = self.phone()
        plan = app.plan(frame())['plan']

        def late():
            self.clock.forward(3.01)
            return frame()
        for n in range(core.TRIES):
            self.assertEqual(self.code(app.confirm(plan, late)), 'capture_too_old')
            self.assertIn(f'f{app.newest}', self.session.bases)   # the service has read the refused frame, and the app does not use it
            self.assertEqual(app.calls[-1][2], ['f1'] if n < core.BASES else ['alone'], n)   # f1 is one of the last four until four newer frames came
        self.assertEqual(list(self.session.bases), ['f3', 'f4', 'f5', 'f6'])
        self.assertEqual((app.held, app.newest), ({}, 6))
        answer = app.plan(frame())
        self.assertEqual((self.code(answer), app.calls[-1][2], list(app.held)), ('plan', ['alone'], [7]))

    def test_no_base_from_a_refused_request_or_after_an_answer_that_is_not_usable(self):
        app = self.phone()
        self.assertEqual(self.code(app.plan(frame())), 'plan')
        refused = app.plan(frame(arena=True))   # read by the service, then refused: the read of the defender is missing
        self.assertEqual((self.code(refused), refused['frame_ids'], list(self.session.bases), list(app.held), app.newest), ('read_defender', ['f2'], ['f1', 'f2'], [1], 2))
        with self.assertRaises(ValueError):   # 400: an answer came, and it does not say what the service did with the frame
            app.post('plan', dict(device=replay_client.DEVICE, frame='f1'), [frame()])
        self.assertEqual((app.held, app.maybe, app.exact, app.calls[-1][2]), ({}, {}, False, ['f1']))
        self.assertEqual((self.code(app.plan(frame())), app.calls[-1][2]), ('plan', ['alone']))
        self.assertEqual((self.code(app.plan(frame())), app.calls[-1][2][0][0]), ('plan', 'f'))

    def test_the_service_refuses_what_the_rule_of_the_app_must_never_send(self):
        """The negative side: when the app is wrong about a base, the service refuses the frame and the app starts again from a whole frame. Nothing is read from a frame that was not rebuilt."""
        app = self.phone()
        self.assertEqual(self.code(app.plan(frame())), 'plan')
        app.held = {1: frame()}   # the app holds other bytes for f1 than the service
        answer = app.plan(frame())
        self.assertEqual((self.code(answer), answer['refused']['again'], app.held), ('bad_frame', 'fresh_frame', {}))
        self.assertEqual((self.code(app.plan(frame())), app.calls[-1][2]), ('plan', ['alone']))
        app.held, app.newest = {40: frame()}, 40   # a base that the service never had
        self.assertEqual((self.code(app.plan(frame())), app.held), ('base_gone', {}))
        self.assertEqual(self.code(app.plan(frame())), 'plan')

    # ---- round 2: a request that left the phone and got no answer (wire_table.Phone.fate: it never comes to the service, it comes and the answer is lost, it comes behind later requests) ----

    def lose(self, app, plan, fate, wait=0.0):
        """A Go of APP that gets no answer, then the `not_sent` of the app (Turns.notSent). WAIT: the seconds until the confirm comes. Returns what the service said to the confirm (None: it never came)
        and to `not_sent`."""
        app.fate = dict(confirm=fate)

        def live():
            self.clock.forward(wait if fate == 'late' else 0.0)
            return frame()
        gone = app.confirm(plan, live)
        told = app.result(plan, None, touch='not_sent')
        self.clock.forward(wait if fate == 'held' else 0.0)
        behind = app.deliver()
        return self.code(gone['service'] or (behind[0] if behind else {})), self.code(told)

    def test_a_go_without_an_answer_does_not_cost_the_planning_frame(self):
        """The case of the owner (2026-12-25, 18:26; review 147, M1): the confirm gets no answer, and with the rule of round 1 the next plan went packed alone (1.1 MB). The planning frame is still one of
        the last 4 of the service, whatever became of the confirm: it never came; it came in time and got a GO; it came too late; it came behind the `not_sent` of the app."""
        for fate, wait, said, read in (('never', 0.0, (None, 'plan_gone'), 1), ('late', 0.0, ('go', None), 2), ('late', 3.6, ('capture_too_old', 'plan_gone'), 2), ('held', 3.6, ('capture_too_old', 'plan_gone'), 2)):
            with self.subTest((fate, wait)):
                app = self.phone()
                plan = app.plan(frame())['plan']
                self.assertEqual(self.lose(app, plan, fate, wait), said)
                self.assertEqual((sorted(app.held), sorted(app.maybe), app.newest, app.exact, self.session.frames), ([1], [2], 2, False, read))   # the app counts one ID for the frame; the service gave one, or none
                self.assertEqual(app.calls[-2][2], ['f1'])   # the confirm itself was a difference to the planning frame
                answer = app.plan(frame())
                self.assertEqual((self.code(answer), app.calls[-1][2], answer['frame_ids'], app.maybe), ('plan', ['f1'], [f'f{read + 1}'], {}), answer.get('refused'))
                self.assertLess(app.calls[-1][1], 20_000)
        before = wire_table.Round1(self.service.server.server_port, self.service.token, clock=self.clock)   # the rule of round 1, for the table "before" of wire_table.py --lost
        self.addCleanup(before.http.close)
        before.start(flags=RULES)
        self.lose(before, before.plan(frame())['plan'], 'late', 3.6)
        self.assertEqual((self.code(before.plan(frame())), before.calls[-1][2]), ('plan', ['alone']))
        self.assertGreater(before.calls[-1][1], 100_000)

    def test_a_frame_of_a_request_without_an_answer_is_named_only_when_no_sure_frame_is_left(self):
        """The first plan of a session gets no answer: the next frame names it with the ID that the service gives it. When the service has it, that is a small frame and a plan. When it never came, the
        service refuses the frame (no reading), nothing is a base, and ONE new capture goes packed alone. The same capture again is refused whatever its way is."""
        for fate in ('late', 'never'):
            with self.subTest(fate):
                app = self.phone()
                app.fate = dict(plan=fate)
                self.assertEqual(self.code(app.plan(frame())['service'] or {}), 'plan' if fate == 'late' else None)
                self.assertEqual((app.held, sorted(app.maybe), app.newest, app.exact), ({}, [1], 1, False))
                shot = taken(frame(), self.clock.stamp())
                answer = app.plan(shot)
                self.assertEqual(app.calls[-1][2], ['f1?'])
                if fate == 'late':
                    self.assertEqual((self.code(answer), answer['frame_ids'], sorted(app.held), app.maybe), ('plan', ['f2'], [2], {}))
                    self.assertLess(app.calls[-1][1], 20_000)
                    continue
                self.assertEqual(self.code(answer), 'base_gone', 'the service must refuse a base that it does not have')
                self.assertEqual((answer['refused']['again'], answer['frame_ids'], app.held, app.maybe, app.newest), ('fresh_frame', ['f1'], {}, {}, 1))
                self.assertEqual((list(self.session.bases), self.session.plan), ([], None))   # nothing was read from it
                again = app.plan(shot)
                self.assertEqual((self.code(again), app.calls[-1][2]), ('old_frame', ['alone']))   # its time stamp counts as used
                answer = app.plan(frame())
                self.assertEqual((self.code(answer), app.calls[-1][2], sorted(app.held)), ('plan', ['alone'], [3]))

    def test_a_guess_with_the_id_of_another_frame_fails_at_the_hash(self):
        """The app counts f2 for a live frame that never came. The service gives f2 to the next frame, and the answer to that one is lost too. When f1 has left the last 4, the app names f2 for the live
        frame: the service builds another frame and refuses it by the SHA-256 of the whole frame."""
        app = self.phone()
        self.lose(app, app.plan(frame())['plan'], 'never')
        app.fate = dict(plan='late')
        self.assertEqual((self.code(app.plan(frame())['service']), app.calls[-1][2]), ('plan', ['f1']))
        self.assertEqual((sorted(app.held), sorted(app.maybe), app.newest, app.exact, list(self.session.bases)), ([1], [2], 3, False, ['f1', 'f2']))   # no second guess: the app does not know the ID of that frame
        for n in (3, 4, 5):   # three frames that the service reads and refuses
            refused = app.plan(frame(arena=True))
            self.assertEqual((self.code(refused), refused['frame_ids'], app.calls[-1][2]), ('read_defender', [f'f{n}'], ['f1']))
        self.assertEqual((app.held, sorted(app.maybe), list(self.session.bases)), ({}, [2], ['f2', 'f3', 'f4', 'f5']))
        answer = app.plan(frame())
        self.assertEqual((app.calls[-1][2], self.code(answer)), (['f2?'], 'bad_frame'), 'the service must not read a frame that it built from another base')
        self.assertEqual((answer['refused']['again'], app.maybe, self.session.plan), ('fresh_frame', {}, None))
        self.assertIn('sha256', answer['refused']['text'])
        self.assertEqual((self.code(app.plan(frame())), app.calls[-1][2]), ('plan', ['alone']))

    def test_no_guess_where_the_service_says_that_it_refused(self):
        """A refused plan gives no base, sure or not, although the service keeps most refused frames: the protocol does not say so, and a refusal can come before the service read the frame."""
        app = self.phone()
        refused = app.plan(frame(arena=True))   # the FIRST plan of a session: read, then refused
        self.assertEqual((self.code(refused), refused['frame_ids'], list(self.session.bases), app.held, app.maybe, app.exact), ('read_defender', ['f1'], ['f1'], {}, {}, True))
        self.assertEqual((self.code(app.plan(frame())), app.calls[-1][2]), ('plan', ['alone']))
        plan = app.plan(frame())['plan']
        ticket = app.post('ticket', dict(plan=plan))['ticket']
        early = app.post('confirm', dict(plan=plan, ticket='0' * 16, device=replay_client.DEVICE, captured_ms_ago=0), [frame()])   # refused BEFORE the service read the frame: no ID
        self.assertEqual((self.code(early), early.get('frame_ids'), app.maybe, app.exact, app.newest, self.session.frames, bool(ticket)), ('ticket', None, {}, False, 4, 3, True))

    def test_a_guess_is_named_in_at_most_four_requests(self):
        """The bound when no answer comes at all: the frame of the first lost request leaves the window of 4 counted IDs, and no later frame is a guess (the app does not know its ID)."""
        app = self.phone()
        ways = []
        for _ in range(7):
            app.fate = dict(plan='never')
            app.plan(frame())
            ways.append(app.calls[-1][2][0])
        self.assertEqual((ways, self.session.frames, app.maybe), (['alone'] + ['f1?'] * core.BASES + ['alone'] * 2, 0, {}))

    def test_the_answer_says_how_many_bytes_came_and_how_long_the_body_took(self):
        app = self.phone()
        answer = app.plan(frame())
        self.assertEqual((answer['line']['upload_ms'], 0 < app.calls[-1][1] - answer['line']['bytes'] < 500), (0, True), answer['line'])   # the request is the JSON line and these bytes
        self.assertNotIn('line', app.post('ticket', dict(plan=answer['plan'])))
        # the body of a request that takes 1.5 s to come: server.py reads the clock before and after it
        sent = frame_heads.Sent(frame(), self.clock.stamp(), 'recorder')
        now = self.clock.monotonic()
        slow = self.bridge.call('plan', dict(session=self.session.id, device=replay_client.DEVICE), [sent], now, now + 1.5)
        self.assertEqual((slow['line'], self.code(slow)), (dict(bytes=1895400, upload_ms=1500), 'plan'))
        self.assertNotIn('upload_ms', self.bridge.call('plan', dict(session=self.session.id, device=replay_client.DEVICE), [frame_heads.Sent(frame(), self.clock.stamp(), 'recorder')])['line'])

    def test_the_log_says_where_the_time_since_the_ticket_went(self):
        app = self.phone()
        plan = app.plan(frame())['plan']

        def live():
            self.clock.forward(1.2)   # the ticket answer on its way, the capture, the request on its way
            return frame()
        answer = app.confirm(plan, live)
        self.assertEqual((answer['go'], answer['age_ms'], answer['line']['to_request_ms']), (True, 1200, 1200), answer)
        log = (self.session.folder / 'actions.log').read_text(encoding='utf-8')
        self.assertRegex(log, r'GO given to the app, 1\.200 s after the ticket; the app touches within 1(800|799) ms or not at all \(the request came 1\.200 s after the ticket, its body took 0\.000 s, the checks 0\.000 s\)')

    def test_the_limit_is_3_seconds_whatever_the_line_is(self):
        """The limit guards the time without a picture before the touch. Nothing that a request says or that the service measured about the line moves it: a slow body, a long way of the request."""
        for before, body, go in ((2.9, 0.0, True), (0.4, 2.5, True), (0.4, 2.7, False), (3.01, 0.0, False), (1.0, 2.01, False)):
            with self.subTest((before, body)):
                self.app.start(flags=RULES)
                plan = self.app.plan(frame())['plan']
                ticket = self.app.post('ticket', dict(plan=plan))['ticket']
                self.clock.forward(before)
                sent, came = frame_heads.Sent(frame(), self.clock.stamp(), 'recorder'), self.clock.monotonic()
                self.clock.forward(body)   # the body is on its way
                answer = self.bridge.call('confirm', dict(session=self.session.id, plan=plan, ticket=ticket, device=replay_client.DEVICE, captured_ms_ago=0), [sent], came, self.clock.monotonic())
                self.assertEqual((answer['go'], self.code(answer)), (go, 'go' if go else 'capture_too_old'), answer)
                self.assertEqual(answer['line'], dict(bytes=1895400, upload_ms=round(body * 1000), to_request_ms=round(before * 1000)))
                if go:
                    self.assertIn(answer['touch_within_ms'] + answer['age_ms'], (2999, 3000))   # rounded down: never more than the limit
        self.assertEqual((drag.MAX_CAPTURE_AGE, self.app.post('session/start', dict(mode='preview'))['limits']), (3.0, dict(capture_age_ms=3000, settle_ms=800)))

    def test_a_too_old_confirm_in_preview_asks_for_another_capture(self):
        """Work order 147, point 4: the wish `again` beside the refusal, as in auto-wave. Each live frame has its own ticket and is judged from zero; a capture from before its ticket gets no wish."""
        plan = self.app.plan(frame())['plan']

        def late():
            self.clock.forward(3.01)
            return frame()
        answer = self.app.confirm(plan, late)
        self.assertEqual((answer['go'], self.code(answer), answer['refused']['again'], answer['auto']), (False, 'capture_too_old', 'fresh_frame', None), answer)
        self.assertEqual({k: answer['again'][k] for k in ('code', 'after_ms', 'try', 'of')}, dict(code='too_old', after_ms=400, of=core.TRIES, **{'try': 1}))
        self.assertIn('too old: the request came 3.010 s after the ticket', (self.session.folder / 'actions.log').read_text(encoding='utf-8'))
        other = self.app.confirm(plan, lambda: frame(base.other_board()))   # the next live frame is judged from zero: another board is refused, and that ends the plan
        self.assertEqual((self.code(other), other.get('again')), ('board_changed', None), other)
        for wrong in (dict(captured_ms_ago=5000), {}):   # older than its ticket by the phone, or by its time stamp: the capture is at fault
            plan, old = self.app.plan(frame())['plan'], taken(frame(), self.clock.stamp())
            self.clock.forward(0.9)
            answer = self.app.confirm(plan, lambda: frame() if wrong else old, **wrong)   # noqa: B023
            self.assertEqual((self.code(answer), answer.get('again')), ('capture_too_old', None), answer)
        plan = self.app.plan(frame())['plan']
        for n in range(1, core.TRIES + 1):   # at most 5 live frames for one plan: the last refusal has no wish, and the plan is gone
            answer = self.app.confirm(plan, late)
            self.assertEqual((answer['refused']['again'], (answer.get('again') or {}).get('try')), ('fresh_frame', n) if n < core.TRIES else ('new_plan', None), answer)
        self.assertEqual(self.code(self.app.confirm(plan, lambda: frame())), 'plan_gone')


if __name__ == '__main__':
    unittest.main()
