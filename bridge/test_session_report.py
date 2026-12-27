"""Work order 139 (issue #89): the table of one session. Typed lines in the form of core.py and pictures of a few bytes. One class runs the real service on the frames of test_bridge.py. No recording, no
device (skipped without the recordings: none)."""
import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import session_report  # noqa: E402

RULE = 'the enemy icon reads `unknown` and the flags of this wave do not cover it: read the enemy text and set the flags, or say icon_read "unknown" in a wave step'
SAME = ['wave same: the same bars and the same picture', 'HP bar same: the same bars, none higher than before']
MOVED = 'the picture changed by 0.21, between the idle limit 0.15 and the new limit 0.25'
NOTE = 'a reading that decides nothing: `coins`: the digits of the chest and coin count are the same, and the rule says: wave unsure: ' + MOVED
GOES, OPEN = dict(may_continue=True, reason=None), dict(may_continue=False, reason=None)


def stopped(code, reason):
    return dict(may_continue=False, reason=reason, code=code, phone='A short text.')


class Service:
    """Writes a session folder as core.py does: first the lines of actions.log, then the line of the request in bridge.jsonl. A tenth of a second passes at each line."""

    def __init__(self, folder):
        self.folder, self.tenths, self.journal, self.log = folder, 0, [], []
        self.stamps, self.still = {}, False   # the time stamp of each picture. The same bytes again are the same capture, or (STILL) a new one of a screen on which nothing moves
        folder.mkdir()

    def time(self):
        self.tenths += 1
        part = f'.{self.tenths % 10}00000' if self.tenths % 10 else ''   # isoformat leaves the microseconds out when they are 0
        return f'2026-12-28T10:{self.tenths // 600:02d}:{self.tenths // 10 % 60:02d}{part}+08:00'

    def say(self, name, text):
        self.log.append(f'{self.time()} | {name} | {text}')

    def row(self, call, request, answer, *pictures):
        for p in pictures:
            if self.still or p not in self.stamps:
                self.stamps[p] = 1000 + self.tenths
        frames = [dict(bytes=len(p), format='recorder', stamp=self.stamps[p], sha256=sha256(p).hexdigest()[:16]) for p in pictures]
        self.journal.append(json.dumps(dict(time=self.time(), call=call, request=request, frames=frames, answer=answer), ensure_ascii=False))

    def start(self, mode='preview', **request):
        self.say('bridge', f'session start | mode={mode} speed=full team=- arena=False stage=""')
        self.row('session/start', dict(mode=mode, **request), dict(wave=1, mode=mode, speed='full', auto=GOES if mode == 'auto-wave' else None, limits={}))

    def step(self, step='same', mode='auto-wave', wave=1, **request):
        self.say('bridge', f'wave step {step} | wave={wave} mode={mode} flags={{}} defender=-')
        self.row('session/wave', dict(step=step, mode=mode, **request), dict(wave=wave, mode=mode, flags={}, auto=GOES if mode == 'auto-wave' else None))

    def plan(self, name, plan, *pictures, auto=None, frame=None, ran='full', **answer):
        """PICTURES: (bytes, ID) of the frames that came; FRAME: the ID of a kept picture in their place."""
        self.say(name, f'guarded spin --combo-policy=auto | {name}.log')
        if pictures:
            (self.folder / f'{name}.ref.raw').write_bytes(pictures[0][0])
        self.row('plan', dict(device={}, **({'frame': frame} if frame else {})),
                 dict(dict(plan=plan, wave=1, touch=dict(profile='fast-hold', ms=944, events=[]), first_batch=dict(combos=5, cells=[]), combos=7, moves=27, results={}, enemy_hp='100%', auto=auto,
                           enemy_icon='unknown', search=dict(speed='full', ran=ran)), **({'frame_ids': [i for _, i in pictures]} if pictures else {}), **answer), *(p for p, _ in pictures))

    def refuse(self, call, code, text, *pictures, name='bridge', auto=None, again=None, **request):
        self.say(name, f'{call} refused {code}: {text}')
        self.row(call, request, dict(refused=dict(code=code, phone='A short text.', text=text, cells=[], again='look'), auto=auto, **({'again': again} if again else {}),
                                     **({'frame_ids': [i for _, i in pictures if i]} if any(i for _, i in pictures) else {})), *(p for p, _ in pictures))

    def go(self, name, plan, picture, age=141, auto=None, ticket=None):
        ticket = ticket or f'ticket-{self.tenths}'
        self.row('ticket', dict(plan=plan), dict(ticket=ticket))
        gate = f'drag-gate-{1798423200 * 10 ** 9 + self.tenths * 10 ** 8}.raw'   # the time in nanoseconds, as core.py names it
        self.say(gate, f'{name}.ref.raw | {name}.log | animated=none | guard one drag from (2, 2), 27 moves')
        self.say(gate, f'GO given to the app, {age / 1000:.3f} s after the ticket; the app touches within {3000 - age} ms or not at all')
        (self.folder / gate).write_bytes(picture[0])
        self.row('confirm', dict(plan=plan, ticket=ticket, device={}, captured_ms_ago=0), dict(go=True, plan=plan, touch=dict(ms=944, events=[]), touch_within_ms=3000 - age, age_ms=age, auto=auto, frame_ids=[picture[1]]), picture[0])
        return gate

    def not_sent(self, plan, auto=None):
        self.row('result', dict(plan=plan, touch='not_sent'), dict(wave='same', sub_wave='same', settled=True, board_changed=False, why=['nothing was played'], auto=auto))

    def moving(self, plan, picture):
        """The board still moves: no judgement yet."""
        self.row('result', dict(plan=plan, touch='sent', down_to_up_ms=980), dict(wave='unknown', sub_wave='unknown', settled=False, board_changed=None, why=['the screen has not settled'], again_ms=1050,
                 again=dict(code='board_moves', phone='The board still moves.', after_ms=1050), auto=stopped('board_moves', 'the screen has not settled: send another frame'), frame_ids=[picture[1]]), picture[0])

    def look(self, name, plan, n, picture):
        self.say(name, f'looks again ({n}): picture_moves: {MOVED}; HP bar same: the same bars, none higher than before')
        self.row('result', dict(plan=plan, touch='sent', down_to_up_ms=980), dict(wave='unknown', sub_wave='unknown', settled=False, board_changed=None, why=['the enemy is not clear: ' + MOVED], again_ms=400,
                 again=dict(code='picture_moves', phone='A short text.', after_ms=400, **{'try': n, 'of': 3}), auto=stopped('picture_moves', f'the enemy is not clear: {MOVED}: send another frame'),
                 frame_ids=[picture[1]]), picture[0])

    def judged(self, plan, gate, picture, wave='same', sub='same', why=None, auto=GOES, took=980):
        (self.folder / gate).with_suffix('.post.raw').write_bytes(picture[0])
        self.row('result', dict(plan=plan, touch='sent', down_to_up_ms=took), dict(wave=wave, sub_wave=sub, settled=True, board_changed=True, why=why or SAME, enemy_hp='81%', auto=auto, frame_ids=[picture[1]]), picture[0])

    def write(self, cut_journal=None, cut_log=None):
        """CUT_JOURNAL, CUT_LOG: how many characters of the last line stay; it has no line feed then."""
        for name, lines, cut in (('bridge.jsonl', self.journal, cut_journal), ('actions.log', self.log, cut_log)):
            text = ''.join(line + '\n' for line in lines)
            (self.folder / name).write_text(text if cut is None else text[:len(text) - len(lines[-1]) - 1 + cut], encoding='utf-8')
        return session_report.Session(self.folder)


def picture(n):
    return f'picture {n}'.encode(), f'f{n}'


def run(*args):
    """(exit code, stdout, stderr) of the command in this process."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = session_report.main([str(a) for a in args])
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue(), err.getvalue()


class Folders(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.service = Service(self.tmp / '20261228-100000-ab12')

    def events(self, *words):
        """[(plan, event, text)] of the session, only the events WORDS when they are given."""
        return [(name, word, text) for _, name, word, text in self.service.write().events() if not words or word in words]

    def counts(self):
        session = self.service.write()
        return dict(session.counts(session.events()))


class Preview(Folders):
    """Step 1.4 of the session plan: a path, another path, Go with NO TOUCH, a picture that was too old, then Auto with the question about the enemy."""

    def setUp(self):
        super().setUp()
        s = self.service
        s.start(stage='free stage')
        s.plan('t001', 'aa', picture(1))
        s.plan('t002', 'bb', frame='f1')               # Re-plan: the same picture, so no new one comes
        s.go('t002', 'bb', picture(2))
        s.not_sent('bb')
        s.plan('t003', 'cc', picture(3))
        s.row('ticket', dict(plan='cc'), dict(ticket='old'))
        s.refuse('confirm', 'capture_too_old', 'The frame is older than its ticket (5000 ms by the phone). No touch.', (b'late', None), name='t003', plan='cc', ticket='old')
        s.go('t003', 'cc', picture(4), age=453)
        s.not_sent('cc')
        s.step()
        s.say('t004', 'guarded spin --combo-policy=auto | t004.log')
        s.refuse('plan', 'enemy_rule', RULE, picture(5), auto=stopped('enemy_rule', 'plan was refused: enemy_rule'), device={})
        s.step(mode='preview', icon_read='unknown')
        s.step(icon_read='unknown')
        s.plan('t005', 'dd', picture(6), auto=GOES)
        s.go('t005', 'dd', picture(7), age=516, auto=OPEN)
        s.not_sent('dd', auto=stopped('not_played', 'the app did not execute the last path'))
        s.row('session/stop', {}, dict(stopped=True, folder='x'))

    def test_the_events_in_the_order_of_time(self):
        plan = '7 combos, first batch 5, 27 moves, enemy HP 100%, icon unknown'
        self.assertEqual(self.events(), [
            ('-', 'start', 'mode preview, speed full, stage "free stage"'),
            ('t001', 'plan', plan), ('t002', 'plan', plan),
            ('t002', 'GO', 'age_ms 141, confirm 1 of this plan, the list has 944 ms'),
            ('t002', 'result', 'touch not_sent, board changed no, enemy HP ?; nothing was played'),
            ('t003', 'plan', plan),
            ('t003', 'refused', 'confirm capture_too_old: The frame is older than its ticket (5000 ms by the phone). No touch.'),
            ('t003', 'GO', 'age_ms 453, confirm 2 of this plan, the list has 944 ms'),
            ('t003', 'result', 'touch not_sent, board changed no, enemy HP ?; nothing was played'),
            ('-', 'wave step', 'same, mode auto-wave, icon_read -, now wave 1'),
            ('t004', 'refused', 'plan enemy_rule: ' + RULE),
            ('t004', 'auto stop', 'enemy_rule: plan was refused: enemy_rule'),
            ('-', 'wave step', 'same, mode preview, icon_read unknown, now wave 1'),
            ('-', 'wave step', 'same, mode auto-wave, icon_read unknown, now wave 1'),
            ('t005', 'plan', plan),
            ('t005', 'GO', 'age_ms 516, confirm 1 of this plan, the list has 944 ms'),
            ('t005', 'result', 'touch not_sent, board changed no, enemy HP ?; nothing was played'),
            ('t005', 'auto stop', 'not_played: the app did not execute the last path'),
            ('-', 'end', 'the app ended the session')])

    def test_the_counts(self):
        counts = self.counts()
        self.assertEqual(counts['GO'], '3; one confirm for each GO: no (t003: capture_too_old, GO)')
        self.assertEqual(counts['age_ms of each GO'], 't002 141, t003 453, t005 516')
        self.assertEqual(counts['connections of the phone'], '? (no line of the two files names a connection)')
        for label, text in (('capture_too_old', '1'), ('looks again', '0'), ('plan looks again', '0'), ('a reading that decides nothing', '0'), ('icon_read', '2 (unknown 2)'), ('enemy_rule', '1'),
                            ('auto stop', '2 (enemy_rule 1, not_played 1)'), ('refused', '2 (capture_too_old 1, enemy_rule 1)'), ('GO without a judged result', '0'), ('the same confirm two times', '0'),
                            ('failed', '0'), ('pictures that came', '8, no picture two times'), ('lines that cannot be read', '0')):
            self.assertEqual(counts[label], text, label)

    def test_the_command_prints_the_table_and_the_counts(self):
        self.service.write()
        code, out, err = run(self.service.folder)
        self.assertEqual((code, err), (0, ''))
        lines = out.splitlines()
        self.assertRegex(lines[0], r'^SESSION 20261228-100000-ab12 \| 10:00:00 to 10:00:\d\d \| 21 requests: session/start 1, plan 5, ticket 4, confirm 4, result 3, session/wave 3, session/stop 1$')
        self.assertIn('COUNTS', lines)
        self.assertRegex(out, r'(?m)^10:00:\d\d +t002 +GO +age_ms 141, ')
        self.assertRegex(out, r'(?m)^capture_too_old +1$')

    def test_one_confirm_for_each_go(self):
        s = self.service = Service(self.tmp / 'one')
        s.start()
        s.plan('t001', 'aa', picture(1))
        s.go('t001', 'aa', picture(2))
        s.not_sent('aa')
        self.assertEqual(self.counts()['GO'], '1; one confirm for each GO: yes')

    def test_the_same_confirm_sent_two_times(self):
        """A phone that sends a request again after a broken connection: the second one has the ticket of the first one, and the service refuses it."""
        s = self.service = Service(self.tmp / 'twice')
        s.start()
        s.plan('t001', 'aa', picture(1))
        s.go('t001', 'aa', picture(2), ticket='one')
        s.refuse('confirm', 'plan_gone', 'this plan is not open any more', (b'picture 2', None), plan='aa', ticket='one')
        counts = self.counts()
        self.assertEqual((counts['the same confirm two times'], counts['GO'], counts['GO without a judged result']), ('1', '1; one confirm for each GO: no (t001: GO, plan_gone)', '1 (t001)'))
        self.assertRegex(counts['pictures that came'], r'^3, 1 MORE THAN ONE TIME: f2 10:00:\d\d = f\? 10:00:\d\d$')

    def test_a_screen_on_which_nothing_moved(self):
        """Work order 176: equal pictures with newer time stamps are captures of a still screen and no fault. The last one of them that comes again is one."""
        s, still = self.service, '; 2 equal to an earlier one, with a newer time stamp: a screen on which nothing moved'
        s.still = True
        for n in (1, 2):
            s.plan(f't00{n + 5}', f'e{n}', (picture(7)[0], f'f{n + 7}'))
        self.assertEqual(self.counts()['pictures that came'], '10, no picture two times' + still)
        s.still = False
        s.refuse('plan', 'old_frame', 'The time stamp of this frame is not newer', (picture(7)[0], 'f10'), device={})
        self.assertRegex(self.counts()['pictures that came'], r'^11, 1 MORE THAN ONE TIME: f9 10:00:\d\d = f10 10:00:\d\d' + still + '$')


class AutoWave(Folders):
    def test_the_looks_after_a_move_and_the_two_pictures_of_a_note(self):
        """The wait for a board that moves and the wish for another look are no stop of auto; the judgement after them is."""
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        gate = s.go('t001', 'aa', picture(2), auto=OPEN)
        s.moving('aa', picture(3))
        for n in (1, 2, 3):
            s.look('t001', 'aa', n, picture(3 + n))
        s.say('t001', NOTE)
        s.judged('aa', gate, picture(7), 'unknown', 'same', ['wave unknown: ' + MOVED, SAME[1]], stopped('picture_moved', 'the wave is unknown: ' + MOVED))
        s.refuse('plan', 'auto_stopped', 'auto-wave has stopped', picture(8), auto=stopped('picture_moved', 'the wave is unknown: ' + MOVED), device={})
        post = gate.replace('.raw', '.post.raw')
        self.assertEqual(self.events('again', 'note', 'result', 'auto stop'), [   # core._judge compares the picture after the move with the LIVE picture (f2), not with the planning picture t001.ref.raw
            *(('t001', 'again', f'looks again ({n} of 3): picture_moves: the enemy is not clear: {MOVED}') for n in (1, 2, 3)),
            ('t001', 'note', f'coins: {gate} (f2) AND {post} (f7) | wave unsure: {MOVED}'),
            ('t001', 'result', f'touch sent, DOWN to UP 980 ms (the list has 944 ms), board changed yes, enemy HP 81%; wave unknown: {MOVED}; {SAME[1]} | pictures: {gate} (f2) and {post} (f7)'),
            ('t001', 'auto stop', 'picture_moved: the wave is unknown: ' + MOVED)])   # the refused plan after it repeats the same stop: one line
        counts = self.counts()
        self.assertEqual((counts['looks again'], counts['a reading that decides nothing'], counts['auto stop']), ('3 (picture_moves 3)', '1 (coins 1)', '1 (picture_moved 1)'))

    def test_the_live_picture_of_a_move_is_the_one_that_got_the_go(self):
        """A live picture that was refused, and the GO of an older move, are not the picture of this move. Without the line of the GO nobody knows it: `?`."""
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        s.judged('aa', s.go('t001', 'aa', picture(2), auto=OPEN), picture(3))
        s.plan('t002', 'bb', picture(4), auto=GOES)
        s.refuse('confirm', 'gate_refused', 'x', picture(5), name='t002', plan='bb')
        gate = s.go('t002', 'bb', picture(6), auto=OPEN)
        s.say('t002', NOTE)
        s.judged('bb', gate, picture(7), 'unknown', 'same', ['wave unknown: ' + MOVED, SAME[1]], stopped('picture_moved', 'the wave is unknown: ' + MOVED))
        post = gate.replace('.raw', '.post.raw')
        self.assertEqual(self.events('note'), [('t002', 'note', f'coins: {gate} (f6) AND {post} (f7) | wave unsure: {MOVED}')])
        s.journal = [line for line in s.journal if not ('"go": true' in line and '"plan": "bb"' in line)]
        self.assertEqual(self.events('note'), [('t002', 'note', f'coins: ? AND {post} (f7) | wave unsure: {MOVED}')])
        self.assertTrue(self.events('result')[-1][2].endswith(f' | pictures: ? and {post} (f7)'))

    def test_a_note_before_the_touch_names_a_picture_that_nobody_saved(self):
        """core._gate refuses the live picture before drag.py can save it."""
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        s.row('ticket', dict(plan='aa'), dict(ticket='k'))
        s.say('bridge', NOTE)
        s.refuse('confirm', 'wave_not_same', 'the enemy is not surely the one of the last frame', picture(2), name='t001', auto=stopped('wave_not_same', 'confirm was refused: wave_not_same'),
                 again={'code': 'picture_moves', 'phone': 'x', 'after_ms': 400, 'try': 1, 'of': 5}, plan='aa', ticket='k')
        self.assertEqual(self.events('note', 'refused', 'auto stop'), [
            ('t001', 'note', 'coins: t001.ref.raw AND f2: NOT SAVED | wave unsure: ' + MOVED),
            ('t001', 'refused', 'confirm wave_not_same: the enemy is not surely the one of the last frame | asks for another picture (1 of 5): picture_moves'),
            ('t001', 'auto stop', 'wave_not_same: confirm was refused: wave_not_same')])

    def test_a_confirm_that_asks_for_another_picture(self):
        """Review 139, L7: when the app sends that picture, the GO can come and nobody taps. So this is no stop. An app that does not send it stops (the app of before work order 137), and then it is one."""
        late, wish = stopped('capture_too_old', 'confirm was refused: capture_too_old'), {'code': 'too_old', 'phone': 'x', 'after_ms': 400, 'of': 3}
        for then, asks, stops in (('go', 2, 0), ('last try', 2, 1), ('plan', 2, 1), ('wave step', 2, 1), ('nothing', 2, 1), ('another plan', 1, 1)):
            with self.subTest(then):
                s = self.service = Service(self.tmp / then)
                s.start('auto-wave')
                s.plan('t001', 'aa', picture(1), auto=GOES)
                for n in range(1, asks + 1):
                    s.row('ticket', dict(plan='aa'), dict(ticket=f'k{n}'))
                    s.refuse('confirm', 'capture_too_old', 'x', picture(1 + n), name='t001', auto=late, again={**wish, 'try': n}, plan='aa', ticket=f'k{n}')
                if then == 'go':
                    s.judged('aa', s.go('t001', 'aa', picture(4), auto=OPEN), picture(5))
                elif then == 'last try':   # no wish any more
                    s.refuse('confirm', 'capture_too_old', 'x', picture(4), name='t001', auto=late, plan='aa')
                elif then == 'plan':       # it repeats the stop: one line
                    s.refuse('plan', 'auto_stopped', 'auto-wave has stopped', picture(4), auto=late, device={})
                elif then == 'wave step':  # the user looked at the enemy and tapped
                    s.step()
                elif then == 'another plan':
                    s.refuse('confirm', 'plan_gone', 'x', picture(4), auto=late, plan='bb')
                counts = self.counts()
                self.assertEqual((counts['asks for another picture'], counts['auto stop']), (f'{asks} (too_old {asks})', f'{stops} (capture_too_old {stops})' if stops else '0'))
                self.assertEqual(self.events('auto stop'), [('t001', 'auto stop', 'capture_too_old: confirm was refused: capture_too_old')] * stops)

    def test_a_note_before_a_plan_has_the_last_judged_picture(self):
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        gate = s.go('t001', 'aa', picture(2), auto=OPEN)
        s.judged('aa', gate, picture(3))
        s.say('bridge', NOTE)
        s.say('bridge', 'plan looks again: picture_moves: the enemy is not surely the one of the last frame')
        s.row('plan', dict(device={}), dict(need=dict(frames=3, gap_ms=400, code='picture_moves', phone='x', why='the enemy is not surely the one of the last frame'), auto=GOES, frame_ids=['f4']), picture(4)[0])
        s.say('bridge', NOTE)
        s.refuse('plan', 'wave_not_same', 'the enemy is not surely the one of the last frame', picture(5), picture(6), picture(7), auto=stopped('wave_not_same', 'plan was refused: wave_not_same'), device={})
        post = gate.replace('.raw', '.post.raw')
        self.assertEqual(self.events('note', 'again'), [
            ('-', 'note', f'coins: {post} (f3) AND f4: NOT SAVED | wave unsure: {MOVED}'),
            ('-', 'again', 'plan looks again: picture_moves: the enemy is not surely the one of the last frame'),
            ('-', 'note', f'coins: {post} (f3) AND one of f5: NOT SAVED, f6: NOT SAVED, f7: NOT SAVED | wave unsure: {MOVED}')])
        self.assertEqual(self.counts()['plan looks again'], '1 (picture_moves 1)')

    def test_as_many_notes_as_pictures_are_one_for_each(self):
        s = self.service
        s.start('auto-wave')
        for _ in range(3):
            s.say('bridge', NOTE)
        s.refuse('plan', 'wave_not_same', 'x', picture(5), picture(6), picture(7), auto=stopped('wave_not_same', 'plan was refused: wave_not_same'), device={})
        self.assertEqual([text.partition(' | ')[0] for _, _, text in self.events('note')], [f'coins: ? AND f{n}: NOT SAVED' for n in (5, 6, 7)])

    def test_a_wave_step_takes_the_last_judged_picture_away_and_a_refused_one_does_not(self):
        for refused, first in ((True, 'drag-gate-'), (False, '? AND')):
            s = self.service = Service(self.tmp / f'step-{refused}')
            s.start('auto-wave')
            s.plan('t001', 'aa', picture(1), auto=GOES)
            s.judged('aa', s.go('t001', 'aa', picture(2), auto=OPEN), picture(3))
            if refused:
                s.refuse('session/wave', 'read_not_recorded', 'READ_NOT_RECORDED: the screen is `dialog`', picture(4), step='same', defender='unlisted', icon_read='unknown')
            else:
                s.step()
            s.say('bridge', NOTE)
            s.refuse('plan', 'wave_not_same', 'x', picture(5), auto=stopped('wave_not_same', 'plan was refused: wave_not_same'), device={})
            (_, _, text), = self.events('note')
            self.assertTrue(text.startswith('coins: ' + first), text)
            if refused:   # what the user said stands in the table all the same
                self.assertIn(('-', 'wave step', 'same, defender unlisted, icon_read unknown'), self.events('wave step'))

    def test_a_wave_step_inside_a_plan_request_counts_too(self):
        """core.make_plan makes the step first. So the picture before it is no witness for the next plan, and its `icon_read` is one of the session."""
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        s.judged('aa', s.go('t001', 'aa', picture(2), auto=OPEN), picture(3))
        s.row('plan', dict(device={}, wave_step=dict(step='next', icon_read='unknown')), dict(need=dict(frames=5, gap_ms=150, why='GO and END marks'), auto=GOES, frame_ids=['f4']), picture(4)[0])
        s.say('bridge', NOTE)
        s.refuse('plan', 'wave_not_same', 'x', picture(5), auto=stopped('wave_not_same', 'plan was refused: wave_not_same'), device={})
        self.assertEqual(self.events('wave step', 'note'), [('-', 'wave step', 'next, icon_read unknown'), ('-', 'note', f'coins: ? AND f5: NOT SAVED | wave unsure: {MOVED}')])
        self.assertEqual(self.counts()['icon_read'], '1 (unknown 1)')

    def test_a_move_without_a_judgement_is_named(self):
        """The wait for a board that moves does not close a move, and a result that was refused does not close it either."""
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        s.go('t001', 'aa', picture(2), auto=OPEN)
        s.moving('aa', picture(3))
        s.plan('t002', 'bb', picture(4), auto=GOES)
        s.go('t002', 'bb', picture(5), auto=OPEN)
        s.refuse('result', 'old_frame', 'no new capture', (b'picture 5', 'f6'), name='t002', plan='bb', touch='sent')
        self.assertEqual(self.counts()['GO without a judged result'], '2 (t001, t002)')

    def test_an_older_stop_in_the_answer_that_wants_another_look(self):
        """core._auto: a stop that is there already wins over the reason to wait. It is a stop, and the later answer repeats it."""
        s, fault = self.service, stopped('fault', 'plan failed: ValueError')
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        gate = s.go('t001', 'aa', picture(2), auto=OPEN)
        s.row('result', dict(plan='aa', touch='sent'), dict(wave='unknown', sub_wave='unknown', settled=False, board_changed=None, why=['x'], again_ms=400, again={'code': 'picture_moves', 'phone': 'x', 'after_ms': 400, 'try': 1, 'of': 3},
                                                            auto=fault, frame_ids=['f3']), picture(3)[0])
        stop = [('t001', 'auto stop', 'fault: plan failed: ValueError')]
        self.assertEqual(self.events('auto stop'), stop)
        s.judged('aa', gate, picture(4), auto=fault)
        self.assertEqual(self.events('auto stop'), stop)

    def test_a_picture_that_the_folder_cannot_name(self):
        """A `screencap` picture is kept as other bytes, so no file has its hash: `file ?`, and not `NOT SAVED`. A planning picture that is gone is said too."""
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        (s.folder / 't001.ref.raw').unlink()
        s.say('bridge', NOTE)
        s.refuse('confirm', 'wave_not_same', 'x', picture(2), name='t001', auto=stopped('wave_not_same', 'confirm was refused: wave_not_same'), plan='aa')
        s.journal[-1] = s.journal[-1].replace('"format": "recorder"', '"format": "screencap"')
        self.assertEqual(self.events('note'), [('t001', 'note', f'coins: t001.ref.raw: NOT SAVED AND f2: file ? | wave unsure: {MOVED}')])

    def test_a_stop_is_one_line_and_after_a_wave_step_it_is_a_new_one(self):
        s = self.service
        s.start('auto-wave')
        for n in (1, 2):
            for _ in range(2):
                s.refuse('plan', 'enemy_rule', RULE, auto=stopped('enemy_rule', 'plan was refused: enemy_rule'), device={})
            s.step()
        self.assertEqual(len(self.events('auto stop')), 2)
        self.assertEqual((self.counts()['enemy_rule'], self.counts()['auto stop']), ('4', '2 (enemy_rule 2)'))

    def test_a_stop_without_a_code_is_a_question_mark(self):
        """The service of before work order 130 gave no code."""
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        gate = s.go('t001', 'aa', picture(2), auto=OPEN)
        s.row('result', dict(plan='aa', touch='sent'), dict(wave='unknown', sub_wave='unknown', settled=False, why=['the screen has not settled'], again_ms=1050,
                                                            auto=dict(may_continue=False, reason='the screen has not settled: send another frame'), frame_ids=['f3']), picture(3)[0])
        s.judged('aa', gate, picture(4), 'changed', 'unknown', ['wave changed: x', 'HP bar unknown: y'], dict(may_continue=False, reason='the wave is changed: x'))
        self.assertEqual(self.events('auto stop'), [('t001', 'auto stop', '?: the wave is changed: x')])

    def test_the_second_search_of_fast_has_the_name(self):
        s = self.service
        s.start()
        s.say('t001', 'guarded spin --combo-policy=auto | t001.log')
        s.plan('t002', 'aa', picture(1), ran='full after fast', first_live_kind='sticky')
        self.assertEqual(self.events('plan'), [('t002', 'plan', '7 combos, first batch 5, 27 moves, enemy HP 100%, icon unknown, search full after fast, first_live_kind sticky')])

    def test_five_pictures_for_the_marks_are_no_look_again(self):
        s = self.service
        s.start()
        s.row('plan', dict(device={}), dict(need=dict(frames=5, gap_ms=150, why='GO and END marks'), auto=None, frame_ids=['f1']), picture(1)[0])
        self.assertEqual(self.events('need', 'again'), [('-', 'need', '5 pictures of the same board: GO and END marks')])
        self.assertEqual(self.counts()['plan looks again'], '0')


class Lines(Folders):
    def test_a_line_that_cannot_be_read_is_counted_and_shown(self):
        s = self.service
        s.start()
        s.plan('t001', 'aa', picture(1))
        good = len(s.journal)
        s.journal += ['{"time": "2026-12-28T10:00:01+08:00", "call": "pl', '[1, 2]', '{"time": "2026-12-28T10:00:01+08:00", "call": "plan", "request": {}, "frames": []}',
                      '{"time": "10:00", "call": "plan", "request": {}, "frames": [], "answer": {}}', '{"time": "2026-12-28T10:00:01+08:00", "call": "plan", "request": {}, "frames": [], "answer": {"auto": "yes"}}',
                      'x' * 300]
        s.log += ['a line without a time', '2026-12-28T10:00:01+08:00 | bridge']
        s.write()
        code, out, err = run(s.folder)
        self.assertEqual((code, err), (0, ''))
        self.assertRegex(out, r'(?m)^lines that cannot be read +8$')
        for n, why in enumerate(('no JSON', 'no JSON object', '`answer` is not there', 'no time of the service', 'a part of the request or of the answer has another form', 'no JSON')):
            self.assertIn(f'  bridge.jsonl line {good + 1 + n}: {why}', out)
        self.assertIn(': a line without a time', out)
        self.assertIn(': ' + 'x' * session_report.SHOWN + ' ...', out)
        self.assertIn('| 2 requests: session/start 1, plan 1\n', out)   # the good lines still count

    def test_a_cut_last_line_is_counted_and_shown(self):
        """Review 139, L3: a line of the log that was cut after its second bar still had three parts, so the report took it for a whole line and counted nothing."""
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        s.say('t001', NOTE)
        last = s.log[-1]
        for keep in (len(last), last.index('decides n') + 9, last.index(' | ') + 1, 3):   # without its line feed only; in the text; in the name; in the time
            with self.subTest(keep):
                s.write(cut_log=keep)
                code, out, err = run(s.folder)
                self.assertEqual((code, err), (0, ''))
                self.assertRegex(out, r'(?m)^a reading that decides nothing +0$')
                self.assertRegex(out, r'(?m)^lines that cannot be read +1$')
                self.assertIn(f'\n  actions.log line {len(s.log)}: the line is cut (no line feed at its end): {last[:min(keep, session_report.SHOWN)]}', out)
        s.write()
        self.assertRegex(run(s.folder)[1], r'(?m)^lines that cannot be read +0$')

    def test_no_reason_for_an_end_that_the_journal_cannot_show(self):
        """The last line of the journal is the `session/stop` of the app, and it is cut. No new session began."""
        s = self.service
        s.start()
        s.say('bridge', 'session stop')
        s.row('session/stop', {}, dict(stopped=True, folder='x'))
        ends = lambda session: [text for _, _, word, text in session.events() if word == 'end']   # noqa: E731
        for keep in (40, len(s.journal[-1])):
            with self.subTest(keep):
                session = s.write(cut_journal=keep)
                self.assertEqual(ends(session), ['?: the last line of bridge.jsonl cannot be read'])
                self.assertEqual([(name, number) for name, number, *_ in session.unread], [('bridge.jsonl', 2)])
        self.assertEqual(ends(s.write()), ['the app ended the session'])
        s.journal.insert(1, 'x')   # a bad line that is not the last one hides nothing about the end
        self.assertEqual(ends(s.write()), ['the app ended the session'])

    def test_a_line_that_cannot_be_read_hides_the_names_of_a_note(self):
        """The line can be a later judgement or a wave step, and a line of the log before the next request can belong to it: `?`, and no name of an older picture."""
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        gate = s.go('t001', 'aa', picture(2), auto=OPEN)
        s.judged('aa', gate, picture(3))
        good = len(s.journal)
        s.row('ticket', dict(plan='aa'), dict(ticket='k'))
        s.say('bridge', NOTE)
        s.refuse('plan', 'wave_not_same', 'x', picture(4), device={})
        first = lambda: [text.partition(' | ')[0] for _, _, text in self.events('note')]   # noqa: E731
        self.assertEqual(first(), [f'coins: {gate.replace(".raw", ".post.raw")} (f3) AND f4: NOT SAVED'])
        s.journal.insert(good, '{"time": ')         # before the ticket: the note belongs to the plan, and the judged picture is not sure
        self.assertEqual(first(), ['coins: ? AND f4: NOT SAVED'])
        s.journal[good:good + 2] = s.journal[good + 1:good - 1:-1]   # directly before the plan: the note can belong to this line
        self.assertEqual(first(), ['coins: ? AND ?'])

    def test_two_sessions_in_one_file(self):
        """The service cannot write this, a person can. The counts are sums, and the last judged picture of the first session is none of the second one."""
        s = self.service
        for name, plan, n in (('t001', 'aa', 1), ('t002', 'bb', 4)):
            s.start('auto-wave')
            if n > 1:
                s.say('bridge', NOTE)
                s.refuse('plan', 'wave_not_same', 'x', picture(9), device={})
            s.plan(name, plan, picture(n), auto=GOES)
            s.judged(plan, s.go(name, plan, picture(n + 1), auto=OPEN), picture(n + 2))
        s.write()
        code, out, err = run(s.folder)
        self.assertEqual((code, err), (0, ''))
        self.assertEqual(out.split('\n')[1], 'NOTE bridge.jsonl holds 2 sessions: each count is a sum, and a name (t001, f1, a file) can belong to another one of them')
        self.assertRegex(out, r'(?m)^GO +2; ')
        self.assertRegex(out, r' note +coins: \? AND f9: NOT SAVED \| ')
        one = self.service = Service(self.tmp / 'one')
        one.start()
        one.write()
        self.assertNotIn('NOTE bridge.jsonl holds', run(one.folder)[1])

    def test_two_files_that_do_not_agree(self):
        """A line that one file has lost is said, it is not taken for a zero."""
        s = self.service
        s.start('auto-wave')
        s.plan('t001', 'aa', picture(1), auto=GOES)
        s.go('t001', 'aa', picture(2), auto=OPEN)
        s.look('t001', 'aa', 1, picture(3))
        s.log = [line for line in s.log if 'GO given' not in line and 'looks again' not in line]
        counts = self.counts()
        for label in ('GO', 'looks again'):
            self.assertIn('1 in bridge.jsonl, 0 in actions.log: THE TWO FILES DO NOT AGREE', counts[label])

    def test_a_request_that_failed_has_no_line_in_the_journal(self):
        """Its lines in the log are not those of the next request: neither the name of a plan nor the pictures of a note."""
        s = self.service
        s.start()
        s.say('t001', 'guarded spin --combo-policy=auto | t001.log')
        s.say('bridge', NOTE)
        s.say('bridge', 'plan failed: BadRequest: device: {awake, game_foreground, display}')
        s.refuse('plan', 'phone_state', 'Phone is not awake. No touch.', device={})
        self.assertEqual(self.events('failed', 'note', 'refused'), [
            ('-', 'note', f'coins: ? AND ? | wave unsure: {MOVED}'),
            ('-', 'failed', 'plan failed: BadRequest: device: {awake, game_foreground, display}'),
            ('-', 'refused', 'plan phone_state: Phone is not awake. No touch.')])
        self.assertEqual(self.counts()['failed'], '1')

    def test_a_line_and_its_request_can_have_one_time(self):
        """The clock of the PC steps: in the recorded sessions the line of a refusal and its request often have the same microsecond."""
        s = self.service
        s.start('auto-wave')
        s.say('bridge', NOTE)
        s.log[-1] = ' | '.join([json.loads(s.journal[-1])['time'], *s.log[-1].split(' | ')[1:]])   # the time of the request before it: this line is its last one
        s.plan('t001', 'aa', picture(1), auto=GOES)
        session = s.write()
        self.assertEqual([len(row.lines) for row in session.rows], [2, 1])
        self.assertEqual(session.rest, [])

    def test_the_clock_of_the_pc_can_go_back(self):
        """A time service sets it back by 5 s between two requests. The lines before that stay with their request; a line after it can stand one request too early, and none is lost."""
        s = self.service
        s.start()
        for tenths, code in ((100, 'one'), (50, 'two'), (150, 'three')):
            s.tenths = tenths
            s.refuse('plan', code, 'x', device={})
        session = s.write()
        self.assertEqual([[text for *_, text in row.lines] for row in session.rows[1:]], [['plan refused one: x', 'plan refused two: x'], [], ['plan refused three: x']])
        self.assertEqual(session.rest, [])

    def test_the_exit_line_of_the_last_move_is_no_plan(self):
        """In preview a move without a result is closed by the next `plan` request: core.py writes its exit line there."""
        s = self.service
        s.start()
        s.plan('t001', 'aa', picture(1))
        s.go('t001', 'aa', picture(2))
        s.say('drag-gate-7.raw', 'exit=3 | no settled frame after the move; the next planning frame was judged')
        s.say('t001', 'guarded spin exit 3 | do not retry automatically')
        s.refuse('plan', 'wave_step', 'the wave changed: another line-up. Read the enemy, then make the wave step', picture(3), device={})
        self.assertEqual(self.events('refused'), [('-', 'refused', 'plan wave_step: the wave changed: another line-up. Read the enemy, then make the wave step')])

    def test_a_refusal_whose_text_says_failed_is_no_failed_request(self):
        s = self.service
        s.start()
        s.say('t001', 'search failed: x')   # core.py writes the line of a failed request with the name `bridge` only
        s.refuse('confirm', 'gate_refused', 'the pacer self-test failed: x', picture(1), plan='aa')
        self.assertEqual((self.counts()['failed'], self.events('refused')), ('0', [('?', 'refused', 'confirm gate_refused: the pacer self-test failed: x')]))

    def test_the_end_by_a_new_session_and_a_request_that_still_runs(self):
        s = self.service
        s.start()
        s.say('bridge', 'session stop')
        self.assertEqual(self.events('end'), [('-', 'end', 'a new session began')])

    def test_a_session_that_the_app_ended_has_one_end(self):
        """core.start writes `session stop` a second time into the folder of a session that is already over."""
        s = self.service
        s.start()
        s.say('bridge', 'session stop')
        s.row('session/stop', {}, dict(stopped=True, folder='x'))
        s.say('bridge', 'session stop')
        self.assertEqual(self.events('end'), [('-', 'end', 'the app ended the session')])

    def test_a_text_can_hold_a_line_separator(self):
        s = self.service
        s.start(stage='a\u2028b')
        self.assertEqual(len(self.service.write().rows), 1)

    def test_one_scale_for_every_zone(self):
        at = session_report.moment
        self.assertEqual(at('2026-12-28T10:00:00+08:00'), at('2026-12-28T02:00:00+00:00'))
        self.assertEqual(at('2026-12-28T10:00:00.000001+08:00') - at('2026-12-28T10:00:00+08:00'), 1)
        self.assertLess(at('2026-12-28T23:59:59.999999-05:30'), at('2026-12-29T00:00:00-05:30'))
        for text in ('2026-12-28T10:00:00', '10:00', '', '2026-00-28T10:00:00+08:00', '2026-12-28 10:00:00+08:00'):
            with self.assertRaises(ValueError, msg=text):
                at(text)


class NoTable(Folders):
    def refused(self, folder, *words):
        code, out, err = run(folder)
        self.assertEqual((code, out), (2, ''))
        for word in words:
            self.assertIn(word, err)

    def test_a_wrong_folder_gives_a_reason_and_no_table(self):
        self.service.start()
        self.service.write()
        self.refused(self.tmp / 'nothing', 'there is no such folder')
        self.refused(self.service.folder / 'bridge.jsonl', 'there is no such folder')
        self.refused(self.tmp, 'It holds 1 session folders, the newest is 20261228-100000-ab12')
        spin = self.tmp / 'spin'
        spin.mkdir()
        (spin / 'actions.log').write_text('2026-12-28T10:00:00+08:00 | n1 | guarded spin --dry | n1.log\n', encoding='utf-8')
        self.refused(spin, 'This is no session folder of the service')

    def test_files_without_one_good_line(self):
        self.service.start()
        self.service.write()
        journal, log = self.service.folder / 'bridge.jsonl', self.service.folder / 'actions.log'
        kept = journal.read_bytes()
        for data in (b'', b'\n\n', b'hello\n', b'\xff\xfe\x00'):
            journal.write_bytes(data)
            self.refused(self.service.folder, 'no line of it is a request of the service')
        journal.write_bytes(kept)
        log.write_bytes(b'')
        self.refused(self.service.folder, 'no line of it has the form `TIME | NAME | TEXT`')
        log.unlink()
        self.refused(self.service.folder, 'actions.log: there is no such file')

    def test_no_folder_at_all(self):
        self.assertEqual(run()[0], 2)

    def test_a_fault_of_the_report_is_no_table(self):
        self.service.start()
        self.service.row('result', dict(plan='aa', touch='sent'), dict(wave='changed', sub_wave='same', why=[1], board_changed=[]))   # a list where the service has yes, no or nothing
        self.service.write()
        self.refused(self.service.folder, 'fault: TypeError')


class RealService(unittest.TestCase):
    """The two names of a note against the two pictures that core.py really gave to its rule: the service of this repository over HTTP, with the frames and the helpers of test_bridge.py."""

    @classmethod
    def setUpClass(cls):
        import test_bridge   # it loads the tools: only this class needs them
        cls.real = test_bridge
        test_bridge.Looks.setUpClass()
        cls.addClassCleanup(test_bridge.Looks.tearDownClass)

    def setUp(self):
        self.rig, self.noted = self.real.Looks(), []
        self.rig.setUp()
        self.addCleanup(self.rig.doCleanups)
        core, rule, note = self.real.core, self.real.wave_look.judge_frames, self.real.core.Bridge._note

        def judge(before, after, **more):
            verdict = rule(before, after, **more)
            verdict.pictures = before, after
            return verdict

        def noted(bridge, session, name, verdict):
            if verdict.note:
                self.noted.append(verdict.pictures)
            return note(bridge, session, name, verdict)
        for owner, name, new in ((self.real.wave_look, 'judge_frames', judge), (core.Bridge, '_note', noted)):
            self.enterContext(self.real.patch.object(owner, name, new))

    def names(self):
        """[(first, second)] of the notes of this session: the files that hold the pictures that the rule got, and what the report says."""
        folder = self.rig.session.folder
        files = {path.name: self.real.drag.raw_frame(path.read_bytes()) for path in folder.glob('*.raw')}
        true = [tuple(next((name for name, frame in files.items() if (frame == picture).all()), 'NOT SAVED') for picture in pictures) for pictures in self.noted]
        said = [text.partition(' | ')[0].partition(': ')[2].split(' AND ') for _, _, word, text in session_report.Session(folder).events() if word == 'note']
        return true, [tuple('NOT SAVED' if text.endswith('NOT SAVED') else text.partition(' (')[0] for text in pair) for pair in said]

    def test_the_two_pictures_of_each_kind_of_note(self):
        """Review 139, M1: for a note after a move the report named the planning picture, and the service had compared the live one."""
        look, rig = dict(count=(1, 250)), self.rig
        rig.auto(rig.shot(80, **look))
        plan = rig.app.plan(rig.shot(80, **look))['plan']
        self.assertEqual(rig.app.confirm(plan, lambda: rig.shot(80, art=200, **look))['again']['code'], 'picture_moves')   # before the touch: the plan stays open
        self.assertTrue(rig.app.confirm(plan, lambda: rig.shot(80, **look))['go'])
        self.assertEqual(rig.judged(plan, rig.shot(60, self.real.other_board(), art=200, **look))['auto']['code'], 'picture_moved')   # after the move
        true, said = self.names()
        self.assertEqual((len(true), said), (2, true))
        self.assertEqual(true[0], ('t001.ref.raw', 'NOT SAVED'))
        self.assertRegex(' '.join(true[1]), r'^(drag-gate-\d{19})\.raw \1\.post\.raw$')
        self.noted.clear()
        plan = rig.move(80, **look)
        self.assertTrue(rig.after(plan, rig.shot(60, self.real.other_board(), **look))['auto']['may_continue'])
        self.assertEqual(rig.app.plan(rig.shot(60, self.real.other_board(), art=200, **look))['need']['code'], 'picture_moves')   # before the next plan
        true, said = self.names()
        self.assertEqual((len(true), said), (1, true))
        self.assertRegex(' '.join(true[0]), r'^drag-gate-\d{19}\.post\.raw NOT SAVED$')
        rig.auto(rig.shot(100, **look))   # another enemy with a full bar beside the same counts (issue #113)
        rig.app.confirm(rig.app.plan(rig.shot(100, **look))['plan'], lambda: rig.shot(100, art=200, **look))
        self.assertEqual([text.partition(' AND ')[0] for _, _, word, text in session_report.Session(rig.session.folder).events() if word == 'note'], ['coins_yes: t001.ref.raw'])


class Words(unittest.TestCase):
    def test_the_service_still_writes_the_words_that_the_report_looks_for(self):
        """A word of core.py that changes would make a count 0, and a 0 looks like a good answer."""
        core = (HERE / 'core.py').read_text(encoding='utf-8')
        for words in (session_report.SPIN, session_report.NOTE, session_report.LOOK, session_report.PLAN_LOOK, session_report.GO_LINE, session_report.FAILED, ' refused {refusal.code}: ', 'the rule says: ',
                      'session stop', 'age_ms=', 'again_ms=', "['frame_ids']", 'hex()[:16]'):
            self.assertIn(words, core)

    def test_the_folder_names_of_the_help_are_those_of_the_service(self):
        self.assertIn("RUNS = HERE.parent / 'phone' / 'screenshots' / 'bridge'", (HERE / 'server.py').read_text(encoding='utf-8'))
        self.assertTrue(re.search(r'phone/screenshots/bridge/DATE-TIME-ID', session_report.__doc__))


if __name__ == '__main__':
    unittest.main()
