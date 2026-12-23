"""Work order 122 through the HTTP interface: time stamps, packed frames and differences, "same pixels, same verdict", the readings beside the search. No recordings, no device: the frames of test_bridge.py."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import time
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

RULES = {'--first-combos': '3+'}
frame, taken = base.frame, replay_client.taken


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
        return self.app.send(name, dict(body, session=self.app.session, frames=[dict(dict(bytes=len(data), format='recorder', stamp=time.perf_counter_ns()), **entry)]), [data])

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
        self.assertEqual(self.code(self.plan_with(dict(format='recorder'), png)), 'old_frame')   # the pixels came before, in a refused request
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

    def test_a_result_without_a_format_is_no_planning_frame(self):
        """`result` still takes a bare size. The ID of such a frame does not make it a planning frame."""
        plan = self.go(base.raw(base.filled(80)), base.raw(base.filled(80)))
        self.app.stamps, self.session.stamp = False, None
        after = base.raw(base.filled(60), base.other_board())
        self.assertFalse(self.app.result(plan, after)['settled'])
        when, board = self.session.move['seen']
        self.session.move['seen'] = when - 1.5, board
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
        when, board = self.session.move['seen']
        self.session.move['seen'], self.session.move['seen_stamp'] = (when - 1.5, board), 1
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
        one = taken(frame())
        self.assertEqual(self.code(self.app.plan(one)), 'plan')
        for stamp in (one.stamp, one.stamp - 1, 1):   # another picture with the stamp of an earlier capture, or an older one
            self.assertEqual(self.code(self.app.plan(taken(frame(), stamp))), 'old_frame')
        plan = self.app.plan(frame())['plan']
        self.assertEqual(self.code(self.app.confirm(plan, lambda: taken(frame(), one.stamp))), 'old_frame')
        self.assertEqual(self.code(self.app.confirm(plan, frame)), 'go')

    def test_the_same_picture_with_a_new_stamp_is_still_an_old_frame(self):
        one = frame()
        self.app.plan(one)
        self.assertEqual(self.code(self.app.plan(taken(one, time.perf_counter_ns()))), 'old_frame')

    def test_a_stamp_of_a_refused_frame_counts(self):
        stamp = time.perf_counter_ns()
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
        old = taken(frame())   # captured now, 0.8 s and more before the ticket comes
        time.sleep(0.9)
        answer = self.app.confirm(plan, lambda: old, captured_ms_ago=0)
        self.assertEqual((answer['go'], self.code(answer), answer['refused']['again']), (False, 'capture_too_old', 'fresh_frame'))
        self.assertIn('before its ticket', answer['refused']['text'])
        self.assertEqual(self.code(self.app.confirm(plan, frame)), 'go')

    def test_a_result_settles_by_the_captures_too(self):
        plan = self.go(base.raw(base.filled(80)), base.raw(base.filled(80)))
        after = [taken(base.raw(base.filled(60), base.other_board())) for _ in range(2)]   # two captures from the same moment, sent one second apart
        self.assertFalse(self.app.result(plan, after[0])['settled'])
        when, board = self.session.move['seen']
        self.session.move['seen'] = (when - 1.5, board)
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

    def test_an_empty_difference_is_no_new_capture(self):
        one = frame()
        self.app.plan(one)
        self.assertEqual(self.code(self.plan_with(*self.packed(one, one, base='f1'))), 'old_frame')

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
        """Not for a plan (Heads), but a read step and a result may be native."""
        frames = [Heads.native(self, frame()) for _ in range(2)]
        for wanted, data in zip((2_000_000, 100_000), frames):
            self.app.read(data)
            self.assertLess(self.app.wire, wanted)
        self.assertEqual(list(self.session.bases.values()), frames)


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
            ticket, when = self.session.plan['ticket']
            self.session.plan['ticket'] = ticket, when - 3.0
            self.session.plan['received'] -= 3.0   # the stamps are not the matter here
            return frame()
        self.assertEqual(self.code(self.app.confirm(plan, late)), 'capture_too_old')
        self.session.plan['received'] += 3.0
        self.session.plan['call']['expires'] -= 200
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
        self.assertEqual(codes - set(core.PHONE), set())
        texts = [*core.PHONE.values(), core.Refusal('shocked_maybe', 'run spin.sh --x', cells=[(1, 1)]).answer()['phone'], core.Refusal('shocked_maybe', 'run spin.sh --x', cells=[]).answer()['phone']]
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
            when, board = self.session.move['seen']
            self.session.move['seen'], self.session.move['seen_stamp'] = (when - 1.5, board), 1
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


if __name__ == '__main__':
    unittest.main()
