"""Work order 123: records real conversations with the PC service for the JVM tests of the phone client (../resources/bridge/NAME.jsonl).

    .venv\\Scripts\\python android/app/src/test/record/record_answers.py [NAME...]  writes all files, or these
    .venv\\Scripts\\python android/app/src/test/record/record_answers.py --live DIR  a service for LiveServiceTest: frames and settings in DIR, until DIR/stop exists
    .venv\\Scripts\\python android/app/src/test/record/record_answers.py --live DIR --recorded RUN MOVE...  the same with the RECORDED frames of the moves MOVE of the run folder RUN (work order 137)

The service, the planner and the gate are the real ones over HTTP, with the made-up frames of bridge/test_bridge.py (no recording of the owner, no device). The text reader is a stand-in, as in
that test. One line for each call: the request as the app must send it (without the entries of the frames: each has its size, the format `recorder` and a time stamp), the number of frames, the status and the whole answer.
Run it again after a change of bridge/PROTOCOL.md: the tests compare every request of the app with these requests.

The scenes of the rules of a wave (work order 153, issue #134): `rules` and `rules_open` are conversations of the app, `rules_more` has the other answers of `session/rules`. They need a service with the list
of options (`features: options` in `health`). `rules` also writes ../resources/bridge/options.json, the whole answer of `GET /v1/options`.

The scenes of the switch "no Go" (work order 172): `no_go`, `no_go_eye`, `no_go_new`, `no_go_again`. They need `infos` in the answer of a plan, and the session of an app that knows how long 2消 counts.

The scenes of 2消 for the battle or for one turn (work order 171): `twos_battle`, `twos_off`, `twos_turn`, `twos_rule`, `twos_end`, `twos_lost`, `twos_end_lost`, `twos_go_lost`, `twos_unseen`, `twos_other`. They need a service with `twos_stay` in `features`. Each of
them also writes options_twos.json, the answer of `GET /v1/options?twos_stay`.

The scenes of 轉化 (work order 173): `turned_battle`, `turned_turn`, `turned_both`. They need a service with `turned_runes` in `features`. Each of them also writes options_turned.json, the answer of
`GET /v1/options?twos_stay&turned_runes`.
"""
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / 'bridge'))
import test_bridge as fixtures  # noqa: E402
import cv2  # noqa: E402
import defender  # noqa: E402  (the reader of the enemy icon: the tracked pictures of the icons are its examples)
import numpy as np  # noqa: E402

OUT = HERE.parent / 'resources' / 'bridge'
DEVICE = fixtures.replay_client.DEVICE
frame, raw, filled, other = fixtures.frame, fixtures.raw, fixtures.filled, fixtures.other_board
NEW_WAVE = dict(bars='one_a100', art=200)


def with_icon(picture, name, side=None):
    """PICTURE (540x1170) with the skill icon NAME of the tracked examples under a `CD` label, and with the timed mark SIDE at the left edge: the service names it as on a recorded frame."""
    folder, x = fixtures.FIX / 'defender', 88
    label = cv2.imread(str(folder / 'cd.png'), cv2.IMREAD_GRAYSCALE)   # how red each pixel of the label is
    spot = picture[226:226 + label.shape[0], x:x + label.shape[1]]
    spot[:] = 45
    spot[..., 2] = np.minimum(45 + label.astype(int), 255)
    marks = [(defender.SLOT_TOP - defender.MARGIN, x + defender.SLOT_LEFT - defender.MARGIN, name)] + ([(313, 2, side)] if side else [])
    for top, left, file in marks:
        icon = cv2.imread(str(folder / f'{file}.png'))
        picture[top:top + icon.shape[0], left:left + icon.shape[1]] = icon
    return picture


class Talk:
    def __init__(self, http, bridge, token):
        self.http, self.bridge, self.token, self.rows, self.session = http, bridge, token, [], None

    def say(self, call, frames=(), **fields):
        if call != 'session/start':
            fields = dict(session=self.session, **fields)
        # The time stamps come from the clock of the test service, which only the fixtures move (work order 157). With the real clock a fast machine was behind it, and a good live frame was `captured before its ticket`
        body = dict(fields, frames=[dict(bytes=len(f), format='recorder', stamp=fixtures.Http.clock.stamp()) for f in frames]) if frames else fields
        self.http.request('POST', '/v1/' + call, json.dumps(body).encode() + b'\n' + b''.join(frames), {'X-Bridge-Token': self.token})
        reply = self.http.getresponse()
        answer = json.loads(reply.read())
        self.session = answer.get('session', self.session)
        self.rows.append(dict(call=call, request=fields, frames=len(frames), status=reply.status, answer=answer))
        return answer

    def get(self, call):
        """A call without a body (`health`, `options`). It is no row: the app asks these apart from the calls of a conversation."""
        self.http.request('GET', '/v1/' + call, headers={'X-Bridge-Token': self.token})
        reply = self.http.getresponse()
        return reply.status, json.loads(reply.read())

    def start(self, **fields):
        return self.say('session/start', mode='preview', stage='', flags=fields.pop('flags', {'--first-combos': '3+'}), arena=False, use_team_ignores=False, **fields)

    def plan(self, *frames, **fields):
        return self.say('plan', frames, device=DEVICE, **fields)

    def step(self, step, mode='preview', frames=(), **fields):
        return self.say('session/wave', frames, step=step, mode=mode, **fields)

    def confirm(self, plan, live, late=0, age=0, **word):
        """LATE: the checks of the service end so many seconds after the ticket. AGE: what the phone says about the age of the picture (ms); the tests of the app do not compare this field."""
        ticket = self.say('ticket', plan=plan['plan'])['ticket']
        if late:   # the clock of the service, as in test_bridge
            name, when = self.bridge.session.plan['ticket']
            self.bridge.session.plan['ticket'] = name, when - late
        return self.say('confirm', [live], plan=plan['plan'], ticket=ticket, device=DEVICE, captured_ms_ago=age, **word)

    def result(self, plan, *pictures, touch='sent'):
        """Two pictures: the first is never settled; the clock of the second one is moved."""
        took = {} if touch != 'sent' else dict(down_to_up_ms=plan['touch']['ms'])
        for i, picture in enumerate(pictures):
            if i:
                move = self.bridge.session.move
                when, board = move['seen']
                move.update(seen=(when - 1.5, board), seen_stamp=move['seen_stamp'] - 1_500_000_000)
            answer = self.say('result', [picture], plan=plan['plan'], touch=touch, **took)
        return answer

    def move(self, plan, live, after, word=None, **more):
        assert self.confirm(plan, live, **(word or {}))['go']
        return self.result(plan, after, fixtures.again(after), **more)

    def auto(self, flags=None):
        """Into auto-wave as the app does it (order 132 round 2): `no rule` for the icon is a step of its own (Enemy read), and the step of Auto says it again, because the service takes `icon_read`
        from each step alone."""
        self.start(flags=flags or {})
        icon = self.plan(raw(filled(80)))['enemy_icon']
        self.step('same', icon_read=icon)
        self.step('same', 'auto-wave', icon_read=icon)
        return icon


def preview(t):
    t.start()
    first = t.plan(raw(filled(80)))
    second = t.plan(frame=first['frame_ids'][0], exclude=[first['plan']])
    assert second['path'] != first['path']
    said = t.move(second, raw(filled(80)), raw(filled(60), other()))
    assert (said['wave'], said['sub_wave']) == ('same', 'same')
    assert 'plan' in t.plan(frame=said['frame_ids'][-1])
    t.say('session/stop')


def auto(t):
    t.auto()
    plan = t.plan(raw(filled(80)))
    said = t.move(plan, raw(filled(80)), raw(filled(60), other()))
    assert said['auto']['may_continue']
    plan = t.plan(frame=said['frame_ids'][-1])
    said = t.move(plan, raw(filled(60), other()), frame(other(2), **NEW_WAVE))
    assert said['wave'] == 'changed'
    t.step('next')
    assert 'plan' in t.plan(frame(other(2), **NEW_WAVE))
    t.say('session/stop')


def auto_end(after):
    def scene(t):
        t.auto()
        plan = t.plan(raw(filled(80)))
        said = t.move(plan, raw(filled(80)), after())
        while said.get('again_ms') is not None:   # work order 130: the board is still and the enemy is not clear. The service looks at up to three more captures, and each one is a new capture
            said = t.say('result', [after()], plan=plan['plan'], touch='sent', down_to_up_ms=plan['touch']['ms'])
        assert not said['auto']['may_continue']
        t.say('session/stop')
    return scene


def auto_text(t):
    """The pictures say `same`; the text reading beside the next plan says stop."""
    t.auto()
    plan = t.plan(raw(filled(80)))
    fixtures.Http.screen = dict(hp=(300, 1000))
    said = t.move(plan, raw(filled(80)), raw(filled(60), other()))
    assert t.plan(frame=said['frame_ids'][-1])['refused']['code'] == 'auto_stopped'
    fixtures.Http.screen = {}
    t.step('same')   # Plan after auto-wave: the step back to preview. The reason of `auto_stopped` is a free text, so the app does not say `no rule` again
    assert 'plan' in t.plan(raw(filled(60), other()))
    t.say('session/stop')


def auto_refused(t):
    """Auto without a word about the enemy icon: the service refuses the plan."""
    t.start(flags={})
    t.step('same', 'auto-wave')
    assert t.plan(raw(filled(80)))['refused']['code'] == 'enemy_rule'
    t.say('session/stop')


def board_changed(t):
    t.start()
    assert t.confirm(t.plan(raw(filled(80))), raw(filled(80), other()))['refused']['again'] == 'new_plan'
    t.say('session/stop')


def too_old(t):
    """The first picture is too old for the service; the second Go of the user has a new ticket and a new picture."""
    t.start()
    plan = t.plan(raw(filled(80)))
    assert t.confirm(plan, raw(filled(80)), late=3.01)['refused']['again'] == 'fresh_frame'
    said = t.move(plan, raw(filled(80)), raw(filled(60), other()))
    assert said['settled']
    t.plan(frame=said['frame_ids'][-1])
    t.say('session/stop')


def not_sent(t):
    t.start()
    plan = t.plan(raw(filled(80)))
    assert t.confirm(plan, raw(filled(80)))['go']
    t.say('result', plan=plan['plan'], touch='not_sent')
    t.say('session/stop')


def uncertain(t):
    t.start()
    t.move(t.plan(raw(filled(80))), raw(filled(80)), raw(filled(60), other()), touch='uncertain')
    t.say('session/stop')


def full_bar(t):
    """A bar that was full before and after: the result frame is not kept for the next plan."""
    t.start()
    said = t.move(t.plan(raw(filled(100))), raw(filled(100)), raw(filled(100), other()))
    assert (said['wave'], said['sub_wave']) == ('same', 'unknown')
    assert 'plan' in t.plan(raw(filled(100), other()))
    t.say('session/stop')


def no_alternative(t):
    t.start(flags={'--first-combos': '3+', '--end': '0,0'})
    plan = t.plan(raw(filled(80)))
    assert t.plan(frame=plan['frame_ids'][0], exclude=[plan['plan']])['refused']['code'] == 'no_alternative'
    assert t.confirm(plan, raw(filled(80)))['go']
    t.say('result', plan=plan['plan'], touch='not_sent')
    t.say('session/stop')


def marks(t):
    """GO and END marks: the service asks for five pictures."""
    board = lambda name: fixtures.cv2.imread(str(ROOT / 'phone/tools/fixtures/goend-108' / f'{name}.png'))   # noqa: E731
    a, b = board('free-b28-a'), board('free-b28-b')
    t.start(flags={})
    assert t.plan(frame(a))['need']['frames'] == 5
    assert 'plan' in t.plan(*(frame(x) for x in (a, b, a, b, a)))
    t.say('session/stop')


def arena(t):
    shot = lambda: raw(filled(80, arena=True))   # noqa: E731
    t.start()
    assert t.plan(shot())['refused']['code'] == 'read_defender'
    assert t.step('same', frames=[shot()], defender='unlisted', device=DEVICE)['read']
    plan = t.plan(shot())
    said = t.move(plan, shot(), frame(other(), arena=True, **NEW_WAVE))
    assert said['read_defender']
    t.step('next', frames=[frame(other(), arena=True, **NEW_WAVE)], defender='unlisted', device=DEVICE)
    assert 'plan' in t.plan(frame(other(), arena=True, **NEW_WAVE))
    t.say('session/stop')


def enemy_read(t):
    """Order 132, a stage: the service cannot name the enemy icon and refuses auto. The user says `no rule`: a step of its own. Then auto plays the wave, and in the next wave the service asks again."""
    t.start(flags={})
    t.step('same', 'auto-wave')
    assert t.plan(raw(filled(80)))['refused']['code'] == 'enemy_rule'
    t.step('same', icon_read='unknown')
    t.step('same', 'auto-wave', icon_read='unknown')
    said = t.move(t.plan(raw(filled(80))), raw(filled(80)), frame(other(), **NEW_WAVE))
    assert said['wave'] == 'changed'
    t.step('next')
    t.step('same', 'auto-wave')
    assert t.plan(frame(other(), **NEW_WAVE))['refused']['code'] == 'enemy_rule'
    t.say('session/stop')


def enemy_offer(t):
    """Order 132, a stage: the service names the icon and its rule in the warning of a preview plan. The user takes this rule, auto plays the wave with it, and the next wave does not have it."""
    now, then = (lambda: raw(with_icon(filled(80), 'combo5'))), (lambda: raw(with_icon(fixtures.drag.raw_frame(frame(other(), **NEW_WAVE)).copy(), 'combo5')))
    t.start(flags={})
    assert t.plan(now())['warnings'][0].startswith('the enemy icon reads `combo_floor:5` (its rule: --total-combos=5+) ')
    assert t.step('same', flags={'--total-combos': '5+'})['flags'] == {'--total-combos': '5+'}
    assert t.step('same', 'auto-wave')['flags'] == {'--total-combos': '5+'}
    plan = t.plan(now())
    assert plan['combos'] >= 5 and not plan['warnings'], plan
    assert t.move(plan, now(), then())['wave'] == 'changed'
    assert t.step('next')['flags'] == {}
    assert t.plan(then())['warnings']
    t.say('session/stop')


def enemy_stop_icon(t):
    """Order 132, a stage: an icon for which the PC always stops, with a side mark that has a rule. The rule alone does not open auto."""
    shot = lambda: raw(with_icon(filled(80), 'hourglass', 'side_com6'))   # noqa: E731
    t.start(flags={})
    t.step('same', 'auto-wave')
    assert t.plan(shot())['refused']['text'].startswith('the enemy icon reads `time_cut+combo_floor:6@side` (its rule: --total-combos=6+) ')
    t.step('same', flags={'--total-combos': '6+'})
    t.step('same', 'auto-wave')
    assert t.plan(shot())['refused']['code'] == 'enemy_rule'
    t.say('session/stop')


def enemy_text(t):
    """Order 132, the arena through the key: the first read comes while the dialog is still open and does not count. After the wave change the step to the next wave opens nothing: the service asks again."""
    now, then = (lambda: raw(filled(80, arena=True))), (lambda: frame(other(), arena=True, **NEW_WAVE))
    t.start(flags={})
    assert t.plan(now())['refused']['code'] == 'read_defender'
    fixtures.Http.screen = dict(dialog=['ok'])
    assert t.step('same', frames=[now()], defender='unlisted', device=DEVICE)['refused']['code'] == 'read_not_recorded'
    fixtures.Http.screen = {}
    assert t.step('same', frames=[now()], defender='unlisted', device=DEVICE)['read']
    assert t.move(t.plan(now()), now(), then())['read_defender']
    t.step('next')
    assert t.plan(then())['refused']['code'] == 'read_defender'
    assert t.step('same', frames=[then()], defender='unlisted', device=DEVICE)['read']
    assert 'plan' in t.plan(then())
    t.say('session/stop')


def enemy_text_icon(t):
    """Order 132, the arena: the user said `no rule`, and the PC reads the icon as a rule. Since order 138 the service itself asks then: the preview plan has the warning with the rule, and auto-wave refuses
    (`enemy_rule`). Before, it went on without this rule, and only the app stopped there."""
    shot = lambda: raw(with_icon(filled(80, arena=True), 'combo5'))   # noqa: E731
    t.start(flags={})
    assert t.plan(shot())['refused']['code'] == 'read_defender'
    assert t.step('same', frames=[shot()], defender='unlisted', device=DEVICE)['read']['icon'] == 'combo_floor:5'
    plan = t.plan(shot())
    assert plan['enemy_icon'] == 'combo_floor:5' and [w.startswith('the enemy icon reads `combo_floor:5` (its rule: --total-combos=5+) ') for w in plan['warnings']] == [True], plan
    t.step('same', 'auto-wave')
    assert t.plan(shot())['refused']['code'] == 'enemy_rule'
    t.say('session/stop')


def enemy_bar(before, after, sub, wave='same'):
    """Order 132 round 2: `no rule` is the word about ONE HP bar of the enemy. A move after which the bar is SUB (`ended`: the next bar; `unknown`: full before and after) ends auto. The next step into
    auto-wave does not say the word again, and the service asks again. WAVE: since order 138 a bar that ended can also be a new enemy (`unknown`)."""
    def scene(t):
        t.auto()
        said = t.move(t.plan(raw(filled(before))), raw(filled(before)), raw(filled(after), other()))
        assert (said['wave'], said['sub_wave'], said['auto']['may_continue']) == (wave, sub, False), said
        t.step('same', 'auto-wave')
        assert t.plan(raw(filled(after), other()))['refused']['code'] == 'enemy_rule'
        t.say('session/stop')
    return scene


def enemy_not_same(t):
    """Order 132 round 2: the HP bar is higher on the live picture of a confirm than on the planning picture, and no move was played (`wave_not_same`: the enemy may be another one). The word is gone: the next step into auto-wave does
    not say it, the service asks again, the user reads again, and then auto plays."""
    t.auto()
    assert t.confirm(t.plan(raw(filled(60))), raw(filled(80)))['refused']['code'] == 'wave_not_same'   # the bar rose without a move
    t.step('same', 'auto-wave')
    assert t.plan(raw(filled(80)))['refused']['code'] == 'enemy_rule'
    t.step('same', icon_read='unknown')
    t.step('same', 'auto-wave', icon_read='unknown')
    assert t.move(t.plan(raw(filled(80))), raw(filled(80)), frame(other(), **NEW_WAVE))['wave'] == 'changed'
    t.say('session/stop')


def enemy_kept(t):
    """Order 132 round 2: a refusal that says nothing about the enemy (the live picture was too old). The word still counts: the next step into auto-wave says it again, and the service plans.
    Order 137: the picture is one from BEFORE its ticket (the phone says an age that is larger than the time since the ticket). For that the service asks for no other picture: something is wrong
    with the capture. (A picture whose checks only took too long gets `again: too_old`: the scene `auto_again_slow`.)"""
    t.auto()
    said = t.confirm(t.plan(raw(filled(80))), raw(filled(80)), age=60_000)
    assert (said['refused']['code'], said['refused']['again'], said.get('again')) == ('capture_too_old', 'fresh_frame', None), said
    t.step('same', 'auto-wave', icon_read='unknown')
    assert t.move(t.plan(raw(filled(80))), raw(filled(80)), frame(other(), **NEW_WAVE))['wave'] == 'changed'
    t.say('session/stop')


def hidden():
    """A live picture of the board of the plan on which something hides the enemy HP bar (bridge/test_bridge.py, class Looks). Each call is a new capture."""
    return frame(bars=None)


def auto_again(t):
    """Order 137, the second live frame of order 130: something hides the enemy HP bar on the first live picture. The service refuses it (`wave_not_same`, `fresh_frame`) and asks for another
    one (`again`: `bar_hidden`, try 1 of 5). The app takes a new ticket and a new picture: GO. The turns go on until the wave changes."""
    t.auto()
    plan = t.plan(raw(filled(80)))
    said = t.confirm(plan, hidden())
    assert (said['refused']['code'], said['refused']['again'], said['again']['code'], said['again']['try'], said['again']['of']) == ('wave_not_same', 'fresh_frame', 'bar_hidden', 1, 5), said
    said = t.move(plan, raw(filled(80)), raw(filled(60), other()))
    assert said['auto']['may_continue'], said
    plan = t.plan(frame=said['frame_ids'][-1])
    said = t.move(plan, raw(filled(60), other()), frame(other(2), **NEW_WAVE))
    assert (said['wave'], said['auto']['code']) == ('changed', 'wave_changed'), said
    t.say('session/stop')


def auto_again_end(t):
    """Order 137: the bar stays hidden. Four wishes, then the fifth live picture ends the plan (`new_plan`, no `again`). Nothing is played. The enemy may be another one: the next step into
    auto-wave says nothing about the icon, and the service asks again."""
    t.auto()
    plan = t.plan(raw(filled(80)))
    for n in range(1, 5):
        assert t.confirm(plan, hidden())['again']['try'] == n
    said = t.confirm(plan, hidden())
    assert (said['refused']['code'], said['refused']['again'], said.get('again')) == ('wave_not_same', 'new_plan', None), said
    t.step('same', 'auto-wave')
    assert t.plan(raw(filled(80)))['refused']['code'] == 'enemy_rule'
    t.say('session/stop')


def auto_again_slow(t):
    """Order 137: the checks of the first live picture ended more than 3.0 s after its ticket (a busy PC). `capture_too_old` with `again: too_old`: it says nothing about the game, and the next live
    picture gets the GO."""
    t.auto()
    plan = t.plan(raw(filled(80)))
    said = t.confirm(plan, raw(filled(80)), late=3.01)
    assert (said['refused']['code'], said['again']['code'], said['again']['try']) == ('capture_too_old', 'too_old', 1), said
    assert t.move(plan, raw(filled(80)), frame(other(), **NEW_WAVE))['wave'] == 'changed'
    t.say('session/stop')


def battle_over(t):
    """Work order 157: the last move of a battle, as both battles of 2026-12-26 ended: the VICTORY banner is the last picture with a board, then the screen is black. The service judges that screen
    (before, it refused it with `bad_frame`), and the step to the next wave begins a new battle without a rule."""
    t.start()
    plan = t.plan(raw(filled(80)))
    assert t.confirm(plan, raw(filled(80)))['go']
    judge = lambda picture: t.say('result', [picture], plan=plan['plan'], touch='sent', down_to_up_ms=plan['touch']['ms'])   # noqa: E731
    fixtures.Http.screen = dict(victory=True)   # what the text reader says about the banner
    assert judge(frame(other(), bars=None)).get('again_ms')
    dark = np.zeros((1170, 540, 3), np.uint8)
    assert judge(raw(dark))['again']['phone'] == fixtures.phone_texts.NO_BOARD   # the reading of the banner begins
    while not t.bridge.session.text.done():
        time.sleep(0.01)
    assert judge(raw(dark))['battle_over']
    fixtures.Http.screen = {}
    assert t.step('next')['rules_now'] == dict(line='plain', open=False)
    assert 'plan' in t.plan(frame(other(2), **NEW_WAVE))
    t.say('session/stop')


def first_live(t):
    """Order 137 (order 127 round 2): a board of a kind that no live wave has proven (locked runes; the board of bridge/test_first_live.py). In auto-wave the plan
    comes with `first_live_kind` and without the word to go on (`auto.code`: `first_live_kind`): the app asks for no ticket. The user goes back to preview (Plan: a wave step that says nothing about
    the icon, because the stop took that word away), sees the name beside the path and taps Go: GO. The recording ends there (`not_sent`)."""
    import test_first_live
    picture = test_first_live.board('lock_glow')
    shot = lambda: frame(picture)   # noqa: E731
    t.start(flags={})
    icon = t.plan(shot())['enemy_icon']
    t.step('same', icon_read=icon)
    t.step('same', 'auto-wave', icon_read=icon)
    held = t.plan(shot())
    assert (held['first_live_kind'], held['auto']['may_continue'], held['auto']['code']) == ('lock_glow', False, 'first_live_kind'), held
    t.step('same')
    plan = t.plan(shot())
    assert (plan['first_live_kind'], plan['auto']) == ('lock_glow', None), plan
    assert t.confirm(plan, shot())['go']
    t.say('result', plan=plan['plan'], touch='not_sent')
    t.say('session/stop')


def proven_kind(t):
    """Order 174: a kind of board that HAS its live proof (every rune of one colour has the no-entry sign; bridge/first_live.py, PROVEN). The answers have no `first_live_kind`, and in auto-wave the plan
    has the word to go on: the app asks for the ticket by itself, and the service gives the GO. The recording ends there (`not_sent`)."""
    import test_first_live
    picture = test_first_live.board('no_entry_sign')
    shot = lambda: frame(picture)   # noqa: E731
    t.start(flags={})
    icon = t.plan(shot())['enemy_icon']
    t.step('same', icon_read=icon)
    t.step('same', 'auto-wave', icon_read=icon)
    plan = t.plan(shot())
    assert ('first_live_kind' in plan, plan['auto'], {r['rule']: r['value'] for r in plan['rules']}['--no-solvable']) == (False, dict(may_continue=True, reason=None), 'w'), plan
    assert t.confirm(plan, shot())['go']
    t.say('result', plan=plan['plan'], touch='not_sent')
    t.say('session/stop')


def enemy_off(t):
    """Order 159, a stage: the session starts with Enemy read OFF (`enemy_read: false`). The PC names the icon of the enemy and its rule, and it asks nothing: no warning in the preview plan, and auto
    plays the wave with the rules of the wave (none here) and with no word about the icon in any step. In the next wave the PC cannot name the icon: the same. A bar that ended holds the next plan as
    with ON, until the step of the user."""
    now, later = (lambda: raw(with_icon(filled(80), 'combo5'))), (lambda: raw(with_icon(filled(60), 'combo5'), other()))
    second = lambda percent, board: raw(filled(percent, art=200), board)   # noqa: E731  (another enemy, an icon without a name)
    assert t.start(flags={}, enemy_read=False)['enemy_read'] is False
    plan = t.plan(now())
    assert (plan['warnings'], plan['icon']) == ([], dict(label='combo_floor:5', flags={'--total-combos': '5+'}, stop=False, code=None, phone=None)), plan
    t.step('same', 'auto-wave')
    said = t.move(t.plan(now()), now(), later())
    assert said['auto']['may_continue'], said
    assert t.move(t.plan(frame=said['frame_ids'][-1]), later(), second(100, other(2)))['wave'] == 'changed'
    t.step('next')
    t.step('same', 'auto-wave')
    plan = t.plan(second(100, other(2)))
    assert (plan['auto']['may_continue'], plan['icon']['label'], plan['icon']['code']) == (True, 'unknown', None), plan
    said = t.move(plan, second(100, other(2)), second(70, other(3)))
    assert said['auto']['may_continue'], said
    said = t.move(t.plan(frame=said['frame_ids'][-1]), second(70, other(3)), second(99, other(4)))
    assert (said['wave'], said['sub_wave'], said['auto']['code']) == ('unknown', 'ended', 'bar_ended'), said
    t.step('same', 'auto-wave')
    assert t.move(t.plan(second(99, other(4))), second(99, other(4)), frame(other(5), bars='one_a100'))['wave'] == 'changed'
    t.say('session/stop')


def enemy_off_arena(t):
    """Order 159, the arena: Enemy read OFF does not cover the read of the defender (a rule of the tools): it is asked as with ON, and again after the wave change. After the read auto plays a wave
    whose icon the PC reads as a rule (with ON the service refuses it: the scene `enemy_text_icon`)."""
    now, then = (lambda: raw(with_icon(filled(80, arena=True), 'combo5'))), (lambda: frame(other(), arena=True, **NEW_WAVE))
    t.start(flags={}, enemy_read=False)
    refused = t.plan(now())['refused']
    assert (refused['code'], refused['icon']['label'], refused['icon']['code']) == ('read_defender', 'combo_floor:5', None), refused
    assert t.step('same', frames=[now()], defender='unlisted', device=DEVICE)['read']['icon'] == 'combo_floor:5'
    assert t.plan(now())['warnings'] == []
    t.step('same', 'auto-wave')
    assert t.move(t.plan(now()), now(), then())['read_defender']
    t.step('next')
    assert t.plan(then())['refused']['code'] == 'read_defender'
    t.say('session/stop')


def another_enemy(t):
    """Order 162 round 2 (review 159, M1), Enemy read OFF: two battles whose end the PC does not see, and nobody taps Next wave. (1) A path in preview, the rest of that battle by hand, then one tap on Auto in
    front of the first enemy of the next battle: one question and no plan. The next tap on Auto is the answer `the same enemy` (its step names the rules of the wave), and auto plays. (2) An HP bar that ended,
    so nobody is sure: Auto and Yes in front of the first enemy of a third battle. The question comes again, for that enemy, and the next tap on Auto plays."""
    rule = {'--total-combos': 'max'}
    second, third = (lambda percent, n: raw(filled(percent, art=200), other(n))), (lambda percent, n: raw(filled(percent, art=120), other(n)))   # noqa: E731
    t.start(flags=rule, enemy_read=False)
    assert 'plan' in t.plan(raw(filled(80)))
    t.step('same', 'auto-wave')
    asked = t.plan(second(100, 1))
    assert (asked['refused']['code'], asked['auto']['may_continue'], asked['rules_now']) == ('another_enemy', False, dict(line='total most', open=False)), asked
    t.step('same', 'auto-wave', flags=rule)
    said = t.move(t.plan(second(100, 1)), second(100, 1), second(70, 2))
    assert said['auto']['may_continue'], said
    said = t.move(t.plan(frame=said['frame_ids'][-1]), second(70, 2), second(99, 3))
    assert (said['wave'], said['sub_wave'], said['auto']['code']) == ('unknown', 'ended', 'bar_ended'), said
    t.step('same', 'auto-wave')
    assert t.plan(third(100, 4))['refused']['code'] == 'another_enemy'
    t.step('same', 'auto-wave', flags=rule)
    said = t.move(t.plan(third(100, 4)), third(100, 4), second(100, 5))
    assert (said['wave'], said['rules_now']['line']) == ('changed', 'total most'), said
    t.step('next')
    t.say('session/stop')


def clears(t):
    """Order 172 (issue #165): each plan says what its path clears, by batch and rune type (`clears`). One move, and the next plan says its own."""
    t.start(flags={})
    plan = t.plan(raw(filled(80)))
    groups = {part: sum(len(one['groups']) for one in plan['clears'][part]) for part in ('first', 'later')}
    assert groups == dict(first=plan['first_batch']['combos'], later=plan['combos'] - plan['first_batch']['combos']) and groups['later'], plan
    assert sum(sum(one['groups']) for one in plan['clears']['first']) == len(plan['first_batch']['cells']), plan
    said = t.move(plan, raw(filled(80)), raw(filled(60), other()))
    assert t.plan(frame=said['frame_ids'][-1])['clears'] not in (None, plan['clears'])
    t.say('session/stop')


ALONE = dict(nobody_looks=True)   # one tap on Plan at rest with the switch "no Go": plan and play, and nobody sees the path


def no_go(t):
    """Order 172 (issue #166), the switch "no Go" of the app: which lines of `warnings` only inform (`infos`). A wish for colours, whose line only informs. Three taps on Plan, one move each: (1) a new picture; (2) and
    (3) the path that came by itself after the move before."""
    use = stay(t, enemy_read=False)
    if not use:
        return False
    use({'--clear-all': 'w,f,most'})
    said, boards = None, [None, other(), other(2), other(3)]
    for n in range(3):
        plan = t.plan(raw(filled(80), boards[0]), **ALONE) if said is None else t.plan(frame=said['frame_ids'][-1])
        assert len(plan['warnings']) == 1 and plan['infos'] == plan['warnings'] and 'unread' not in plan, plan
        said = t.move(plan, raw(filled(80 - 10 * n), boards[n]), raw(filled(70 - 10 * n), boards[n + 1]), word=None if n else ALONE)
        assert (said['wave'], said['sub_wave']) == ('same', 'same'), said
    assert t.plan(frame=said['frame_ids'][-1])['infos']
    t.say('session/stop')


def no_go_eye(t):
    """Order 172 (issue #166): the lines that need the eye of the user. A move on a full HP bar, and the bar is still full: maybe a NEW enemy. The next path says it (`warnings`, not in `infos`), its Go plays, and the
    bar is still full. The user cuts the answer of the next plan with Stop, so nobody reads its line: the plan of his next tap has it in `unread`, and so has the one after a Stop with that path on the screen. After
    the ticket of a Go it is gone. Then he ends the wave with his own hand and does not tap Next wave: preview has no word about the other enemy in `warnings`, and it has one in `unread`."""
    use = stay(t, enemy_read=False)
    if not use:
        return False
    full = fixtures.phone_texts.STILL_FULL
    said = t.move(t.plan(raw(filled(100)), **ALONE), raw(filled(100)), raw(filled(100), other()), word=ALONE)
    assert (said['wave'], said['sub_wave']) == ('same', 'unknown'), said
    plan = t.plan(raw(filled(100), other()))
    assert (plan['warnings'], plan['infos'], 'unread' in plan) == ([full], [], False), plan
    said = t.move(plan, raw(filled(100), other()), raw(filled(100), other(2)))
    assert t.plan(raw(filled(100), other(2)))['warnings'] == [full]   # the answer that nobody reads
    for _ in range(2):
        plan = t.plan(raw(filled(100), other(2)), **ALONE)
        assert (plan['warnings'], plan['infos'], plan['unread']) == ([], [], [full]), plan
    said = t.move(plan, raw(filled(100), other(2)), raw(filled(60), other(3)))
    assert (said['wave'], said['sub_wave']) == ('same', 'same'), said
    plan = t.plan(frame=said['frame_ids'][-1])
    assert (plan['warnings'], plan['infos'], 'unread' in plan) == ([], [], False), plan
    plan = t.plan(raw(filled(100, art=200), other(4)), **ALONE)
    assert (plan['warnings'], plan['infos'], plan['unread']) == ([], [], [fixtures.phone_texts.OTHER_ENEMY]), plan
    t.say('session/stop')


def no_go_new(t):
    """H1 of the joined version: a wave with a rule about the enemy, and he ends it with his own hand. (1) The plan is one for the old enemy, and the live picture shows the new one: no GO. (2) The next planning picture
    shows no enemy HP bar, also after three more: the path waits for Go. (3) The new enemy stands there: the path waits, and his Go plays it."""
    use, new = stay(t, enemy_read=False), lambda percent=100, board=None: raw(filled(percent, art=200), board)
    if not use:
        return False
    texts = fixtures.phone_texts
    use(TOTAL)
    plan = t.plan(raw(filled(80)), **ALONE)
    assert 'unread' not in plan and not plan['rules_now']['open'], plan
    refused = t.confirm(plan, new(), **ALONE)
    assert (refused['refused']['code'], refused['refused']['phone'], refused['refused']['again']) == ('wave_not_same', texts.SAME_PLAN, 'look'), refused
    need = t.plan(frame(bars=None), **ALONE)['need']
    plan = t.plan(*(frame(bars=None) for _ in range(need['frames'])), **ALONE)
    assert texts.NO_BAR in plan['unread'], plan
    plan = t.plan(new(), **ALONE)
    assert texts.OTHER_ENEMY in plan['unread'], plan
    said = t.move(plan, new(), new(60, other()))
    assert (said['wave'], said['sub_wave']) == ('same', 'same'), said
    t.plan(frame=said['frame_ids'][-1])
    t.say('session/stop')


def no_go_again(t):
    """One tap on Plan with the switch "no Go" looks again as auto does (TASK-REL5-B). A wave with a rule about the enemy, and the enemy is always the same one. (1) A tap whose pictures are clear. (2) On the planning
    picture of the next tap his picture moves: three more, and the second one shows him surely. The first live picture has no HP bar, on the second one his picture moves, the third one gets the GO. (3) The live
    pictures of the third tap have no HP bar: four wishes, and after the fifth one only his Go plays the path."""
    use, texts = stay(t, enemy_read=False), fixtures.phone_texts
    if not use:
        return False
    use(TOTAL)
    clear, moves, bare = (lambda n: raw(filled(80 - 20 * n), other(n))), (lambda n: raw(filled(80 - 20 * n, art=200), other(n))), (lambda n: frame(other(n), bars=None))

    def wish(answer, code, n):
        said, again = answer['refused'], answer['again']
        assert (said['code'], said['again'], said['phone'], again['code'], again['try'], again['of']) == ('wave_not_same', 'fresh_frame', texts.SAME_GO, code, n, 5) and not answer['rules_now']['open'], answer

    for n in range(3):
        plan = t.plan(clear(n) if n != 1 else moves(n), **ALONE)
        if n == 1:
            assert (plan['need']['code'], plan['need']['frames']) == ('picture_moves', 3), plan
            plan = t.plan(moves(n), clear(n), moves(n), **ALONE)
        assert (plan['warnings'], 'unread' in plan, plan['rules_now']['open']) == ([], False, False), plan
        if n == 1:
            wish(t.confirm(plan, bare(n), **ALONE), 'bar_hidden', 1)
            wish(t.confirm(plan, moves(n), **ALONE), 'picture_moves', 2)
        elif n == 2:
            for k in range(1, 5):
                wish(t.confirm(plan, bare(n), **ALONE), 'bar_hidden', k)
            last = t.confirm(plan, bare(n), **ALONE)
            assert (last['refused']['phone'], last['refused']['again'], last.get('again'), last['rules_now']['open']) == (texts.SAME_GO, 'fresh_frame', None, True), last
        said = t.move(plan, clear(n), clear(n + 1), word=ALONE if n < 2 else None)
        assert (said['wave'], said['sub_wave']) == ('same', 'same'), said
        t.plan(frame=said['frame_ids'][-1])   # the path that comes by itself: he taps Stop, and then Plan
    t.say('session/stop')


def rejected(t):
    """A flag that the service does not know (400), and a session that another start has ended."""
    t.start(flags={'--dry': ''})
    t.start()
    t.step('next', flags={'--dry': ''})
    old = t.session
    rows = len(t.rows)
    t.start()
    del t.rows[rows:]
    t.session = old
    assert t.plan(raw(filled(80)))['error'].startswith('session:')


def options(t):
    """The list of options of this service. None, with a word: it has none."""
    status, health = t.get('health')
    if status != 200 or 'options' not in health.get('features', []):
        return print('left out, this service has no list of options (`features` of health)', flush=True)
    status, listed = t.get('options')
    assert status == 200, listed
    return listed


def rules(t):
    """Work order 153: the rules of a wave, as the app sets them. Start without a rule; a set of one rule (the first choice of the first row of the list, so no name of an option is here); a plan with it;
    the same set again, which makes that plan void; the plain wave."""
    listed = options(t)
    if not listed:
        return False
    version, row = listed['options']['version'], listed['options']['wave'][0]
    one = {row['id']: row['choices'][0]['value']}
    said = t.start(flags={})
    assert said['rules_now'] == said['rules'] == dict(line='plain', open=False), said
    taken = t.say('session/rules', options=version, flags=one)
    assert taken['flags'] == one and taken['rules_now']['line'] != 'plain', taken
    plan = t.plan(raw(filled(80)))
    assert plan['rules_now'] == taken['rules_now'] and isinstance(plan['rules'], list), plan
    assert t.say('session/rules', options=version, flags=one)['flags'] == one
    assert t.say('session/rules', options=version, flags={})['rules_now']['line'] == 'plain'
    t.say('session/stop')
    (OUT / 'options.json').write_text(json.dumps(listed, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')


def rules_open(t):
    """Issue #134: rules that are to check, with Enemy read OFF (so nothing asks about the icon). The enemy HP bar ended after a move: the same enemy with its next bar, or another one. The user says `still this
    wave` for a plan in preview: it has the long sentence about the rules as a warning. Auto-wave refuses its plan (`rules_check`), the user sends the same set again ("they are still right"), and then auto plays."""
    listed = options(t)
    if not listed:
        return False
    version, row = listed['options']['version'], listed['options']['wave'][0]
    one = {row['id']: row['choices'][0]['value']}
    now = lambda: raw(filled(99), other())   # noqa: E731
    t.start(flags={}, enemy_read=False)
    t.say('session/rules', options=version, flags=one)
    assert t.move(t.plan(raw(filled(80))), raw(filled(80)), now())['sub_wave'] == 'ended'
    t.step('same')
    plan = t.plan(now())
    assert plan['rules_now']['open'] and ['to check (' in w for w in plan['warnings']] == [True], plan
    t.step('same', 'auto-wave')
    assert t.plan(now())['refused']['code'] == 'rules_check'
    said = t.say('session/rules', options=version, flags=one)
    assert not said['rules_now']['open'] and said['auto']['code'] == 'rules_check', said
    t.step('same', 'auto-wave')
    assert t.move(t.plan(now()), now(), frame(other(2), **NEW_WAVE))['wave'] == 'changed'
    t.say('session/stop')


def rules_more(t):
    """Issue #134: the other answers of `session/rules`, which are no conversation of the app: the question without rules, a set of another list, a pair that cannot go together, the ticket of a plan that a
    set made void, and a set after a wave change."""
    listed = options(t)
    if not listed:
        return False
    version, pair = listed['options']['version'], next(p['ids'] for p in listed['options']['not_together'] if p['rule'] == 'same_value')
    t.start(flags={})
    assert t.say('session/rules', options=version)['rules_now'] == dict(line='plain', open=False)
    assert t.say('session/rules', options='an-old-version', flags={})['refused']['code'] == 'options_changed'
    assert t.say('session/rules', options=version, flags={name: 'f' for name in pair})['refused']['code'] == 'rules_refused'
    plan = t.plan(raw(filled(80)))
    assert t.say('session/rules', options=version, flags={pair[0]: 'f'})['flags'] == {pair[0]: 'f'}
    assert t.say('ticket', plan=plan['plan'])['refused']['code'] == 'plan_gone'
    assert t.move(t.plan(raw(filled(80))), raw(filled(80)), frame(other(), **NEW_WAVE))['wave'] == 'changed'
    assert t.say('session/rules', options=version, flags={})['refused']['code'] == 'wave_step'
    t.say('session/stop')


TWO, TOTAL, SAYS = '--2-match', {'--total-combos': '5+'}, getattr(fixtures.phone_texts, 'TURN', {})   # (a service from before work order 171 has no such texts, and its scenes are left out)


def stay(t, **asks):
    """Work order 171: a session of an app that knows 2消 for the battle and for one turn. Returns the call for a set of rules (Use), or None: another service. ASKS: the switch Enemy read (OFF: nothing asks
    about the icon), which the app says only for OFF."""
    status, health = t.get('health')
    if 'twos_stay' not in health.get('features', []):
        return print('left out, this service has no 2消 that stays (`features` of health)', flush=True)
    listed = t.get('options?twos_stay')[1]
    t.start(flags={}, twos_stay=True, **asks)
    (OUT / 'options_twos.json').write_text(json.dumps(listed, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')

    def use(flags):
        said = t.say('session/rules', options=listed['options']['version'], flags=flags)
        assert said['flags'] == said['rules_now']['flags'] == flags, said
        return said['rules_now']
    return use


def twos_battle(t):
    """2消 for the whole battle over three waves. Next wave takes the other rule away and leaves 2消; in the panel for the next wave 2消 has its mark; the end of the battle takes it away."""
    use = stay(t, enemy_read=False)
    if not use:
        return False
    assert use({**TOTAL, TWO: 'h'}) == dict(line='total 5+ \u00b7 2\u6d88: \u5fc3', open=False, flags={**TOTAL, TWO: 'h'}, stays={TWO: 'h'}, ends='total 5+')
    said = t.move(t.plan(raw(filled(80))), raw(filled(80)), frame(other(), **NEW_WAVE))
    assert said['wave'] == 'changed' and said['rules_now']['stays'] == {TWO: 'h'}, said
    assert t.step('next')['flags'] == {TWO: 'h'}
    second = lambda: frame(other(), **NEW_WAVE)   # noqa: E731
    said = t.move(t.plan(second()), second(), frame(other(2), bars='one_a100', art=90))
    assert said['wave'] == 'changed', said
    assert t.step('next')['flags'] == {TWO: 'h'}   # Use in the panel for the next wave: the step first, then the set
    use({**TOTAL, TWO: 'h'})
    third = lambda: frame(other(2), bars='one_a100', art=90)   # noqa: E731
    plan = t.plan(third())
    assert t.confirm(plan, third())['go']
    fixtures.Http.screen = dict(victory=True)
    dark = np.full((1170, 540, 3), 18, np.uint8)
    dark[640:700, 40:200] = 42
    for _ in range(4):
        fixtures.Http.clock.forward(4)
        said = t.say('result', [raw(dark)], plan=plan['plan'], touch='sent', down_to_up_ms=plan['touch']['ms'])
        reading = t.bridge.session.text
        while reading is not None and not reading.done():
            time.sleep(0.01)
        if 'again_ms' not in said:
            break
    assert said['battle_over'] and said['rules_now']['stays'] == {} and said['rules_now']['ends'] == 'total 5+ \u00b7 2\u6d88: \u5fc3', said
    fixtures.Http.screen = {}
    assert t.step('next')['flags'] == {}
    t.say('session/stop')


def twos_off(t):
    """In the panel for the next wave he takes the mark of 2消 away: the step leaves the rule there, and the empty set that follows it takes it away."""
    use = stay(t, enemy_read=False)
    if not use:
        return False
    use({TWO: 'h'})
    said = t.move(t.plan(raw(filled(80))), raw(filled(80)), frame(other(), **NEW_WAVE))
    assert said['wave'] == 'changed' and said['rules_now']['stays'] == {TWO: 'h'}, said
    assert t.step('next')['flags'] == {TWO: 'h'}
    assert use({}) == dict(line='plain', open=False, flags={}, stays={}, ends=None)
    assert TWO not in [r['rule'] for r in t.plan(frame(other(), **NEW_WAVE))['rules']]
    t.say('session/stop')


def twos_rule(t):
    """`Use rule` of Enemy read after the turn was used up: the app sends the whole set that counts now and the rule of the icon. The turn does not come back, and the 2消 of the battle stays beside the rule."""
    now, then = (lambda: raw(with_icon(filled(80), 'combo5'))), (lambda: raw(with_icon(filled(60), 'combo5'), other()))
    use = stay(t)
    if not use:
        return False
    use({TWO: 'w'})
    use({TWO: 'h,turn'})
    said = t.move(t.plan(now()), now(), then())
    assert said['rules_now']['flags'] == {TWO: 'w'}, said
    plan = t.plan(frame=said['frame_ids'][-1])
    assert plan['warnings'][0] == SAYS['back'] and any('the enemy icon reads `combo_floor:5`' in text for text in plan['warnings']), plan
    assert t.step('same', flags={TWO: 'w', **TOTAL})['rules_now'] == dict(line='total 5+ \u00b7 2\u6d88: \u6c34', open=False, flags={TWO: 'w', **TOTAL}, stays={TWO: 'w'}, ends='total 5+')
    assert t.plan(then())['combos'] >= 5
    t.say('session/stop')


def twos_turn(t):
    """2消 for one turn above one for the battle: a plan, Re-plan and a Go that the check refuses do not use it up. The move that is played does, and the older one is there again."""
    use = stay(t, enemy_read=False)
    if not use:
        return False
    use({TWO: 'w'})
    one = dict(line='2\u6d88: \u6c34\u5fc3 (1 turn)', open=False, flags={TWO: 'w,h,turn'}, stays={TWO: 'w'}, ends='2\u6d88: \u6c34\u5fc3 (1 turn)')
    assert use({TWO: 'w,h,turn'}) == one
    plan = t.plan(raw(filled(80)))
    again = t.plan(frame=plan['frame_ids'][0], exclude=[plan['plan']])
    assert plan['rules_now'] == again['rules_now'] == one, again
    refused = t.confirm(again, raw(filled(80), other(3)))
    assert refused['refused'] and refused['rules_now']['flags'] == one['flags'], refused
    plan = t.plan(raw(filled(80)))
    said = t.move(plan, raw(filled(80)), raw(filled(60), other()))
    assert said['rules_now'] == dict(line='2\u6d88: \u6c34', open=False, flags={TWO: 'w'}, stays={TWO: 'w'}, ends=None), said
    plan = t.plan(frame=said['frame_ids'][-1])
    assert [r['value'] for r in plan['rules'] if r['rule'] == TWO] == ['w'] and plan['warnings'][0] == SAYS['back'], plan
    t.say('session/stop')


def twos_end(t):
    """The last move of the battle uses the turn up. The pictures say the same wave, and the text reading beside the next plan says the end. Nothing is left that the next step could clear."""
    use = stay(t, enemy_read=False)
    if not use:
        return False
    use({TWO: 'h,turn'})
    plan = t.plan(raw(filled(80)))
    fixtures.Http.screen = dict(victory=True)
    said = t.move(plan, raw(filled(80)), raw(filled(60), other()))
    assert said['wave'] == 'same' and said['rules_now']['flags'] == {}, said
    ended = t.plan(frame=said['frame_ids'][-1])
    assert ended['refused']['code'] == 'battle_over' and ended['rules_now']['ends'] is None, ended
    fixtures.Http.screen = {}
    assert t.step('next')['flags'] == {}
    t.say('session/stop')


def twos_lost(t):
    """The answer after the move is lost: the app asks again and gets `plan_gone`, whose rules are the ones of now."""
    use = stay(t, enemy_read=False)
    if not use:
        return False
    use({TWO: 'h,turn'})
    plan = t.plan(raw(filled(80)))
    said = t.move(plan, raw(filled(80)), raw(filled(60), other()))
    assert said['rules_now']['flags'] == {}, said
    gone = t.say('result', [raw(filled(60), other())], plan=plan['plan'], touch='sent', down_to_up_ms=plan['touch']['ms'])
    assert gone['refused']['code'] == 'plan_gone' and gone['rules_now']['flags'] == {}, gone
    t.step('same')
    plan = t.plan(raw(filled(60), other()))
    assert TWO not in [r['rule'] for r in plan['rules']] and plan['warnings'] == [SAYS['over']], plan
    t.say('session/stop')


def twos_end_lost(t):
    """The last move uses the turn up and ends the battle, and that answer is lost. After it only refusals come, so only they say which rules count."""
    use = stay(t, enemy_read=False)
    if not use:
        return False
    use({TWO: 'h,turn'})
    plan, then = t.plan(raw(filled(80))), lambda: frame(other(), **NEW_WAVE)
    fixtures.Http.screen = dict(victory=True)
    said = t.move(plan, raw(filled(80)), then())
    assert said['battle_over'] and said['rules_now']['flags'] == {}, said
    gone = t.say('result', [then()], plan=plan['plan'], touch='sent', down_to_up_ms=plan['touch']['ms'])
    assert gone['refused']['code'] == 'plan_gone' and gone['rules_now']['flags'] == {}, gone
    assert t.step('same')['refused']['code'] == 'battle_over'
    fixtures.Http.screen = {}
    assert t.step('next')['flags'] == {}
    t.say('session/stop')


def twos_go_lost(t):
    """The check refuses a Go, and that answer is lost: the app says `not_sent`. The refusal `plan_gone` has the rules, and they are to check since the refused Go."""
    use = stay(t, enemy_read=False)
    if not use:
        return False
    use({**TOTAL, TWO: 'h'})
    plan = t.plan(raw(filled(80)))
    refused = t.confirm(plan, raw(filled(80), other(3)))
    assert refused['refused']['code'] == 'board_changed' and refused['rules_now']['open'], refused
    gone = t.say('result', plan=plan['plan'], touch='not_sent')
    assert gone['refused']['code'] == 'plan_gone' and gone['rules_now']['open'], gone
    t.say('session/stop')


def twos_unseen(t):
    """A dialog is on the screen after the touch, and the board is the same: nobody knows if the move was played. 2消 for one turn stays, and the next plan says so. The rule about the enemy beside it is to check then."""
    use = stay(t, enemy_read=False)
    if not use:
        return False
    both = {**TOTAL, TWO: 'h,turn'}
    use(both)
    plan = t.plan(raw(filled(80)))
    fixtures.Http.screen = dict(dialog=['OK'])
    said = t.move(plan, raw(filled(80)), raw(filled(80)))
    fixtures.Http.screen = {}
    assert said['wave'] == 'unknown' and not said['board_changed'] and said['rules_now']['flags'] == both, said
    t.step('same')
    plan = t.plan(raw(filled(80)))
    assert plan['rules_now']['open'] and plan['warnings'][1] == SAYS['kept'], plan
    t.say('session/stop')


def twos_other(t):
    """Another battle that the service did not see begin: the coin count of the stage starts again. The next path says it, auto stops with that reason, and Use with the same marks closes it."""
    use, coins = stay(t, enemy_read=False), lambda number: raw(filled(80, count=(0, number)))
    if not use:
        return False
    use({TWO: 'h'})
    t.plan(coins(120))
    plan = t.plan(coins(0))
    assert plan['rules_now']['open'] and plan['warnings'][0].endswith('another battle has begun: check 2\u6d88'), plan
    t.step('same', 'auto-wave')
    refused = t.plan(coins(0))
    assert refused['refused']['code'] == 'rules_check' and refused['refused']['phone'] == fixtures.phone_texts.OTHER_BATTLE, refused
    assert not use({TWO: 'h'})['open']
    t.say('session/stop')


CONVERT = '--convert'


def turned(t):
    """Work order 173: a session of an app with the row `First runes turn` (Enemy read OFF: nothing asks about the icon). Returns the call for a set of rules (Use), or None: another service."""
    _, health = t.get('health')
    if 'turned_runes' not in health.get('features', []):
        return print('left out, this service has no row for the runes that turn (`features` of health)', flush=True)
    listed = t.get('options?twos_stay&turned_runes')[1]
    t.start(flags={}, twos_stay=True, turned_runes=True, enemy_read=False)
    (OUT / 'options_turned.json').write_text(json.dumps(listed, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')

    def use(flags):
        said = t.say('session/rules', options=listed['options']['version'], flags=flags)
        assert said['flags'] == said['rules_now']['flags'] == flags, said
        return said['rules_now']
    return use


def turned_battle(t):
    """轉化 for the whole battle: Next wave takes the other rule away and leaves it. Then he takes its mark away, and marks the number again, which is still there."""
    use = turned(t)
    if not use:
        return False
    assert use({**TOTAL, CONVERT: 'start:6'}) == dict(line='total 5+ \u00b7 \u8f49\u5316 6', open=False, flags={**TOTAL, CONVERT: 'start:6'}, stays={CONVERT: 'start:6'}, ends='total 5+')
    plan = t.plan(raw(filled(80)))
    assert [r['value'] for r in plan['rules'] if r['rule'] == CONVERT] == ['start:6'] and plan['first_live_kind'].startswith('turned_runes+turned_number'), plan
    said = t.move(plan, raw(filled(80)), frame(other(), **NEW_WAVE))
    assert said['wave'] == 'changed' and said['rules_now']['stays'] == {CONVERT: 'start:6'}, said
    assert t.step('next')['flags'] == {CONVERT: 'start:6'}
    assert use({}) == dict(line='plain', open=False, flags={}, stays={}, ends=None)
    use({CONVERT: 'start:6'})
    assert t.plan(frame(other(), **NEW_WAVE))['rules_now']['line'] == '\u8f49\u5316 6'
    t.say('session/stop')


def turned_turn(t):
    """轉化 5 for one turn above 轉化 8 of the battle: a plan, Re-plan and a Go that the check refuses do not use it up. The move that is played does, and the older one is there again."""
    use = turned(t)
    if not use:
        return False
    use({CONVERT: 'start:8'})
    one = dict(line='\u8f49\u5316 5 (1 turn)', open=False, flags={CONVERT: 'start:5,turn'}, stays={CONVERT: 'start:8'}, ends='\u8f49\u5316 5 (1 turn)')
    assert use({CONVERT: 'start:5,turn'}) == one
    plan = t.plan(raw(filled(80)))
    again = t.plan(frame=plan['frame_ids'][0], exclude=[plan['plan']])
    assert plan['rules_now'] == again['rules_now'] == one, again
    refused = t.confirm(again, raw(filled(80), other(3)))
    assert refused['refused'] and refused['rules_now']['flags'] == one['flags'], refused
    said = t.move(t.plan(raw(filled(80))), raw(filled(80)), raw(filled(60), other()))
    assert said['rules_now'] == dict(line='\u8f49\u5316 8', open=False, flags={CONVERT: 'start:8'}, stays={CONVERT: 'start:8'}, ends=None), said
    plan = t.plan(frame=said['frame_ids'][-1])
    assert [r['value'] for r in plan['rules'] if r['rule'] == CONVERT] == ['start:8'] and plan['warnings'][0] == SAYS['+back'], plan
    t.say('session/stop')


def turned_both(t):
    """2消 and 轉化, both for one turn: one move uses the two up, and one line of the next path says it. Use for another rule after it does not bring them back."""
    use = turned(t)
    if not use:
        return False
    assert use({TWO: 'h,turn', CONVERT: 'start:5,turn'})['line'] == '2\u6d88: \u5fc3 (1 turn) \u00b7 \u8f49\u5316 5 (1 turn)'
    said = t.move(t.plan(raw(filled(80))), raw(filled(80)), raw(filled(60), other()))
    assert said['rules_now']['flags'] == {}, said
    plan = t.plan(frame=said['frame_ids'][-1])
    assert plan['warnings'] == [SAYS['over+over']] and 'first_live_kind' not in plan, plan
    use(TOTAL)
    t.say('session/stop')


SCENES = dict(preview=preview, auto=auto, auto_bar_ended=auto_end(lambda: raw(filled(99), other())), auto_bar_unreadable=auto_end(lambda: frame(other(), bars=None)),
              auto_board_same=auto_end(lambda: raw(filled(60))), auto_text=auto_text, auto_refused=auto_refused, board_changed=board_changed, too_old=too_old, not_sent=not_sent, uncertain=uncertain,
              full_bar=full_bar, no_alternative=no_alternative, marks=marks, arena=arena, rejected=rejected,
              enemy_read=enemy_read, enemy_offer=enemy_offer, enemy_stop_icon=enemy_stop_icon, enemy_text=enemy_text, enemy_text_icon=enemy_text_icon,
              enemy_bar_ended=enemy_bar(80, 99, 'ended', 'unknown'), enemy_bar_unknown=enemy_bar(100, 100, 'unknown'), enemy_not_same=enemy_not_same, enemy_kept=enemy_kept,
              auto_again=auto_again, auto_again_end=auto_again_end, auto_again_slow=auto_again_slow, first_live=first_live, proven_kind=proven_kind, battle_over=battle_over, enemy_off=enemy_off,
              enemy_off_arena=enemy_off_arena, another_enemy=another_enemy, clears=clears, no_go=no_go, no_go_eye=no_go_eye, no_go_new=no_go_new, no_go_again=no_go_again, rules=rules, rules_open=rules_open, rules_more=rules_more, twos_battle=twos_battle, twos_off=twos_off,
              twos_turn=twos_turn, twos_rule=twos_rule, twos_end=twos_end, twos_lost=twos_lost, twos_end_lost=twos_end_lost,
              twos_go_lost=twos_go_lost, twos_unseen=twos_unseen, twos_other=twos_other)
SCENES |= dict(turned_battle=turned_battle, turned_turn=turned_turn, turned_both=turned_both)


def live(folder):
    """What LiveServiceTest needs: the pictures of an auto wave of two turns, a screen with the next HP bar of the enemy and one arena screen, and a service with its REAL clock. The service is made here and not by the class `Http` of the bridge tests:
    a test may give that one a clock that stands still. Only the text reader of the screen is the stand-in of those tests."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, picture in dict(before=raw(filled(80)), after=raw(filled(60), other()), ended=raw(filled(99), other()), wave2=frame(other(2), **NEW_WAVE), arena=raw(filled(80, arena=True))).items():
        (folder / f'{name}.raw').write_bytes(picture)
    with tempfile.TemporaryDirectory() as runs, patch.object(fixtures.turn, 'scan', lambda *_: dict(fixtures.SCREEN)), \
            fixtures.replay_client.Service(Path(runs), warm=False, speeds=dict(full=(fixtures.FEW, None))) as service:
        service.bridge.seam.pool = fixtures.nodepool.Pool()   # the node processes of the service, without the OCR engine
        service.bridge.reader = object()
        (folder / 'service.txt').write_text(f'{service.server.server_port}\n{service.token}\n', encoding='ascii')
        print('live', flush=True)
        until = time.monotonic() + 170
        while not (folder / 'stop').exists() and time.monotonic() < until:
            time.sleep(0.2)


def private_folder(folder):
    """Review 137, L7: the recorded screens show the account of the owner. FOLDER must be one that `git check-ignore` names (asked for the path as it will be, also when it does not exist yet).
    Everything else is refused: a folder that Git tracks or can add, a folder outside of a repository, and each case where Git gives no answer."""
    import subprocess
    folder = Path(folder).resolve()
    base = next(p for p in (folder, *folder.parents) if p.is_dir())
    try:
        ignored = subprocess.run(['git', '-C', str(base), 'check-ignore', '-q', str(folder)], capture_output=True, timeout=30).returncode == 0   # 1: not ignored; 128: no repository
    except (OSError, subprocess.SubprocessError):
        ignored = False
    if not ignored:
        sys.exit(f'--recorded: {folder} is not a folder that Git ignores (git check-ignore): the recorded screens show the account of the owner. Use a folder below android/captures/')


def recorded(folder, session, names):
    """Work order 137: what LiveServiceTest needs to play the recorded moves NAMES of the run folder SESSION (the recordings of the main folder, read only) through the app, one auto-wave session for each
    move. The service is the real one with its real clock, the real search and the real text reader; the session of the test names the speed `fast`, as the app does by default.
    FOLDER/moves.txt names the moves. FOLDER/MOVE/ has the screen as the phone would show it: before-N.raw = the still screen before the move (the planning frame, then the capture before the touch),
    after-N.raw = the still screen after it (the capture after the move, then the planning frame and the capture before the touch of the next move when they show the same board), settings.json = the
    fields of the session that the app can set. Only frames of the recorder (540x1170 RGB) are used: the app sends no other kind. The frames show the account of the owner: FOLDER is a local folder
    that Git ignores, and it is deleted after the table is made."""
    import known_states
    import os
    private_folder(folder)   # before anything is read or written
    from replay_session import parse_actions, resolve, use_main_folder_data
    use_main_folder_data()
    if os.environ.get('TOS_REVIEW'):   # a builder worktree has no saved answers of the user
        known_states.REVIEW = Path(os.environ['TOS_REVIEW'])
    seam, drag, rules, run = fixtures.seam, fixtures.drag, fixtures.core.rules, resolve(session)
    size = drag.RAW_BYTES
    turns = [t for t in parse_actions(run) if t.gate and (run / t.gate['id']).is_file()]   # also a move whose plan a person typed (`drag`): its options are not in the log, and the session has none
    board = lambda data: drag.board(seam.decode(data)[1])   # noqa: E731

    def read(name):
        """The bytes of a recorded frame in the form of the recorder, or None. A planning frame that was kept as a PNG of 540x1170 has the pixels of the recorder (as in bridge/auto_stops.py)."""
        if not (run / name).is_file():
            return None
        data = (run / name).read_bytes()
        if len(data) == size:
            return data
        try:
            pixels, _, kind = seam.decode(data)
        except (seam.BadFrame, ValueError):
            return None
        return bytes(pixels) if kind == 'png540' else None

    folder.mkdir(parents=True, exist_ok=True)
    done = []
    for i, t in enumerate(turns):
        if t.name not in names:
            continue
        before = [read(t.ref), read(t.gate['id'])]
        after = [read(t.gate['id'][:-4] + '.post.raw')]
        if None in before or None in after:
            print(f'{t.name}: left out, a frame of the recorder is missing', flush=True)
            continue
        later = turns[i + 1] if i + 1 < len(turns) else None
        for name in (later.ref, later.gate['id']) if later else ():
            data = read(name)
            if data is not None and (board(data) == board(after[0])).all():
                after.append(data)
        fields, left = fixtures.replay_client.fields_of(t)
        fields['flags'] = {k: v for k, v in fields['flags'].items() if k not in rules.ONE_BOARD}   # a flag that names cells is a rule of one board: auto-wave does not take it
        out = folder / f'{session.replace("/", "_")}_{t.name}'
        out.mkdir(exist_ok=True)
        for kind, shots in (('before', before), ('after', after)):
            for n, data in enumerate(shots):
                (out / f'{kind}-{n}.raw').write_bytes(data)
        (out / 'settings.json').write_text(json.dumps(dict(fields, not_set=left, before=len(before), after=len(after))), encoding='utf-8')
        done.append(out.name)
    (folder / 'moves.txt').write_text(''.join(name + '\n' for name in done), encoding='ascii')
    with tempfile.TemporaryDirectory() as runs, fixtures.replay_client.Service(Path(runs)) as service:
        (folder / 'service.txt').write_text(f'{service.server.server_port}\n{service.token}\n', encoding='ascii')
        print('live', ' '.join(done), flush=True)
        until = time.monotonic() + 170
        while not (folder / 'stop').exists() and time.monotonic() < until:
            time.sleep(0.2)


def main():
    if sys.argv[1:2] == ['--live'] and sys.argv[3:4] == ['--recorded']:
        return recorded(Path(sys.argv[2]), sys.argv[4], sys.argv[5:])
    if sys.argv[1:2] == ['--live']:
        return live(Path(sys.argv[2]))
    fixtures.Http.setUpClass()
    try:
        for name, scene in ((n, SCENES[n]) for n in sys.argv[1:] or SCENES):
            fixtures.Http.screen = {}
            app = fixtures.Http.service.app()
            talk = Talk(app.http, fixtures.Http.service.bridge, fixtures.Http.service.token)
            wrote = scene(talk)
            app.http.close()
            if wrote is False:   # the scene needs another service than this one: no file
                continue
            (OUT / f'{name}.jsonl').write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in talk.rows), encoding='utf-8', newline='\n')
            print(name, len(talk.rows), 'calls', flush=True)
    finally:
        fixtures.Http.tearDownClass()


if __name__ == '__main__':
    main()
