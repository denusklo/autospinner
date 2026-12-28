"""Work orders 120, 122 and 130: the sessions of the bridge. A frame in, a path or a named refusal out. See PROTOCOL.md.

Every judgement is one of the phone tools (spin_one.run for a plan, drag.execute_plan for the gate, wave_change and enemy for the result); this file keeps the
state between the requests, names the refusals and writes the run folder. It never touches a phone: it only answers.
"""
from collections import OrderedDict, namedtuple
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
import time

import seam  # first: it sets the import path of the tools
import board_answers
import board_pane
import clock as clocks
import cv2
import defender
import defender_list
import drag
import enemy
import first_live
import frames as frame_heads
import gate_area
import options
import phone_texts
import plan_replay
import plan_result
import replay_session
import route_limit
import rules
import shape_groups
import shield_counts
import spin_one
import status
import team_profile
import touch_profile
import turn
import turned_runes
import twos
import twos_fit
import wave_change
import wave_look
from phone_texts import Why

SETTLE_S = 0.8            # spin_one.SETTLE_SECONDS: the least time between the planning frame and the live frame
STABLE_S = drag.STABLE_SECONDS
ASK_TEXT_S = 6.0           # a screen that moves for so long after a GO is also read as text: the battle can be over
GIVE_UP_S = drag.OBSERVE_MAX_SECONDS   # after a GO: a board that never settles
TRIES = 5                 # live frames for one plan, only after a refusal for the age of the frame (tour skill, LESSONS 19 (a))
STORE_TRIES = 40          # a record of a rune that the owner set waits so many times (two in each request) for the lock of the answer store (issue #159, L4)
HP_FLOOR, HIT_LIMIT = 35, 40   # percent of the team HP (LESSONS 4)
# Work order 166 (review 164, M2: 44.5 s for a board with the green grid and hard rules; the app cuts a plan call after 41 s): the last search of a climb (spin_one.first_batch_search) has ended this many
# seconds after the request came, in both passes together. All that is no search took 4.7 s at most on the PC of the owner (his 114 recorded plan calls 4.0 s, 12 calls of review 166 4.7 s), so the whole call stays under 35 s.
SEARCH_END_S = 28.0
NATIVE = ('screencap', 'png1080', 'reduced')   # frames that came in the size of the screen, or that the app made smaller with the same rule as the service (the average of 2x2 pixels)
# Work order 122: may a plan or a confirm use a frame made smaller by the average of 2x2 pixels (NATIVE: by the app or by this service)? No: only a frame with the label `recorder` (`_planable`).
# The label is a claim of the root helper: a 2x2 frame has the same size, and nothing in it tells the two apart. The cell check of the tools (turn.ordinary) compares each cell with
# examples that the phone made smaller itself. When 21 cells or more are not pixel-identical to an example, it no longer looks for an outline or a crack on a cell; with the 2x2 average that was so on every recorded
# board, and 3 boards that the tools refuse got a GO (reduced_table.py; PROTOCOL.md). True needs examples in the 2x2 scaling first, and a new table.
ACCEPT_2X2 = False
BASES = 4                 # the frames of the session that a difference can name
CLOCKS_S = 0.05           # two clocks over at most 180 s, and the rounding of a time stamp
MODES = ('preview', 'auto-wave')
# speed of a session: (options of the first search, options of a second search when the first one finds no plan, or None). `full` gives the solver no option: that is the search of spin.sh, 8 s and
# up to 5 s more for the wide rungs of a combo floor. The replay table (REPORT, work order 120 round 2) shows what `fast` costs.
SPEEDS = {'full': ((), None), 'fast': (('--search-ms=2000',), ())}
SPEED = 'full'
READ_HINT = ' In the app: close the dialog of the enemy, then make the wave step with the name of the defender and a new frame of the settled battle screen.'
NAME = {'w': 'Water', 'f': 'Fire', 'g': 'Wood', 'l': 'Light', 'd': 'Dark', 'h': 'Heart'}

# text of a tool -> (code, what the app can do): fresh_frame = the same plan with a new live frame; new_plan = a new planning frame; look = the user reads the text first
TEXTS = (
    (r'Capture age', 'capture_too_old', 'fresh_frame'),
    (r'read_defender', 'read_defender', 'look'),
    (r'Live attempt expired|Insufficient time|outside the allowed interval', 'plan_expired', 'new_plan'),
    (r'shield_decision', 'shield_decision', 'look'),
    (r'without a user answer|answer_missing', 'answer_missing', 'look'),
    (r'ABORT=unknown-or-special|unknown_or_special', 'unknown_rune', 'look'),
    (r'ABORT=puzzle_outline', 'shape_outline', 'look'),
    (r'Board comparison refused|board changed after planning', 'board_changed', 'new_plan'),
    (r'ABORT=|MISS|NOT_FOUND|INFEASIBLE|solver_refused', 'no_plan', 'look'),
    (r'solver_timeout|timed out', 'solver_timeout', 'new_plan'),
    (r'BATTLE|not in the foreground|not awake', 'phone_state', 'look'),
)

# The short text for the screen of the phone, by code. The text of the tools names commands of the PC: it is for the log. This table has the refusals of the service; phone_texts.py has the reasons of the
# tools and the reasons why auto-wave stops. The app keeps a copy of THIS table (android/.../ui/Words.kt).
PHONE = {
    'capture_too_old': 'The picture was too old. Capturing again.', 'old_frame': 'The phone sent an old picture. Capturing again.', 'no_stamp': 'The picture has no time stamp.',
    'bad_frame': 'The picture could not be read. Capturing again.', 'base_gone': 'The PC needs a whole picture. Capturing again.', 'format_refused': 'The PC does not accept this kind of picture.',
    'ticket': 'The permission for this picture is gone. Capturing again.', 'busy': 'The PC is still busy.', 'plan_expired': 'The plan is too old. Plan again.', 'plan_gone': 'This plan is not open any more. Plan again.',
    'frame_gone': 'The PC does not have this picture any more. Plan again.', 'board_changed': 'The board changed. Plan again.', 'solver_timeout': 'The search took too long. Plan again.',
    'no_plan': 'No path meets the rules of this wave.', 'no_alternative': 'There is no other path. The last one is still open.', 'preview_only': 'Another path is possible in preview only.',
    'same_move': 'The same move again: look at the game first.', 'phone_state': 'The game is not in front, or the screen is off.', 'unknown_rune': 'A rune is not known. Look at the red cells.',
    'answer_missing': 'A rune state needs your answer on the PC.', 'shield_decision': 'Shielded runes: choose the shield rule of this wave.', 'shape_outline': 'The board shows a shape. Play this turn by hand.',
    'selection_prompt': 'A skill waits for your choice. Choose first.', 'selection_prompt_maybe': 'A skill may be waiting for your choice. Look at the game.',
    'read_defender': 'New enemy: read its text, close the dialog, then confirm the read.', 'read_not_recorded': 'The read did not count. Close the dialog, wait for the battle screen, then try again.',
    'result_missing': 'The last move has no result yet. Look at the game.', 'wave_step': 'The wave changed. Read the enemy, then tap Next wave.', 'wave_not_same': 'The enemy may be another one. Look at the game.',
    'enemy_bar_unreadable': 'The enemy HP bar cannot be read. Auto has stopped.', 'enemy_rule': 'The enemy has a rule that the settings do not cover. Read it.', 'auto_flags': 'Auto uses the rules of the wave only.',
    'auto_stopped': 'Auto has stopped. Look at the game.', 'gate_refused': 'The last check refused the move. Look at the game.',
    # work order 127 round 2: the stops of the kinds that work order 127 opened. The text of the tools tells the operator to run options of the PC that this service does not take (rules.app_text cuts them).
    'sticky_look_unnamed': 'A rune glows and the PC cannot tell why. Read the enemy, then play this turn by hand.',
    'sticky_colour_unreadable': 'The colour of a sticky rune cannot be read. Play this turn by hand.', 'sticky_looks_shocked': 'A glowing rune looks shocked. Play this turn by hand.',
    'sticky_too_many': 'Too many glowing runes. Play this turn by hand.', 'locked_runes_cleared': 'No path keeps every locked rune. Play this turn by hand.',
    'defender_list': 'The PC does not play this defender from the app. Play this wave by hand.'}


def phone_text(code, cells=()):
    """The short text for the phone of a refusal, a stop or a wish for another capture. A code that no table knows (a new reason of a tool): a general text; test_phone_texts.py fails for it."""
    known = PHONE.get(code) or phone_texts.LATER.get(code) or phone_texts.ICONS.get(code) or phone_texts.STOPS.get(code) or phone_texts.TOOLS.get(code) or wave_look.AGAIN.get(code, (None, None, None))[2]
    return known or ('The PC cannot play this board. Look at the marked runes.' if cells else 'The PC cannot play this board. Look at the game.')


class Refusal(Exception):
    """LOOK (work order 130): a code of wave_look.AGAIN, when another capture of the same screen can clear this refusal. WHY: the reason of the stop that this refusal repeats (its text goes to the phone).
    MORE (work order 138): fields that the answer carries beside the five of every refusal (`icon`, `choices`): an app that does not know them reads the five as before."""
    def __init__(self, code, text, again='look', cells=None, look=None, why=None, more=None):
        super().__init__(text)
        self.code, self.text, self.again, self.look, self.why, self.more = code, text, again, look, why, dict(more or {})
        self.cells = cells if cells is not None else sorted({(int(x), int(y)) for x, y in re.findall(r'(?<![\d.,])([0-5]),([0-4])(?![\d.])', text)}, key=lambda c: (c[1], c[0]))

    def answer(self):
        # (work order 154: a reason can carry its own words for this one answer, `words`: `rules_refused` names the title of the rule. Not `phone` of a stop: an `auto_stopped` keeps its text)
        # (work order 158: a `no_plan` that the solver has proven names the rule and the reason, and two rules that cannot go together have the words of their pair)
        phone = phone_texts.own(self.code, self.text) or getattr(self.why, 'words', None) or phone_text(self.why.code if self.why else self.code, self.cells)
        # work order 127 round 2: the app shows `text`. What tells the user to run an option that the app cannot set is cut there; the whole text of the tools stays in actions.log (_refused).
        return dict(code=self.code, phone=phone, text=rules.app_text(self.text, self.code, phone), cells=[f'{x},{y}' for x, y in self.cells], again=self.again, **self.more)


class BadRequest(ValueError):
    pass


class _IconFirst(BaseException):
    """Work order 138, point 4: the refusal about the enemy icon, raised inside the tools at the start of their first search. No tool catches a BaseException (as seam.FramesNeeded)."""
    def __init__(self, refusal):
        super().__init__(refusal.text)
        self.refusal = refusal


# A frame that the tools can read: raw (540x1170 RGB bytes), frame (BGR picture), kind (what the bytes are), label (the format that its head says), stamp (ns on the clock of the phone); a bare size has no label and no stamp.
Shot = namedtuple('Shot', 'raw frame kind label stamp')
# A frame as it arrived: sent (frames.Sent), data (its whole bytes, or None), digest (of these bytes), problem (the Refusal that _decode raises, or None).
Arrived = namedtuple('Arrived', 'sent data digest problem')


def _shape(text):
    """The cells of the shape in the TEXT of the solver. It names them by their numbers, row by row: in `ABORT=puzzle_outline cells=2,3,4,9,15` the number 9 is column 3 of row 1. Read as `column,row` such a list
    was one wrong rune when it began with two small numbers (issue #132)."""
    numbers = re.search(r'ABORT=puzzle_outline cells=((?:\d+,)*\d+)', text)
    return [(int(n) % 6, int(n) // 6) for n in numbers[1].split(',')] if numbers else []


def named(text):
    """The Refusal of a TEXT of the tools."""
    text = re.sub(r'^(?:GuardRefusal|Refused|Stop|ValueError): ', '', text.strip())
    for pattern, code, again in TEXTS:
        if re.search(pattern, text):
            return Refusal(code, text + (READ_HINT if code == 'read_defender' else ''), again, cells={'read_defender': [], 'shape_outline': _shape(text)}.get(code))
    m = re.match(r'(?:plan_handoff:)?([a-z][a-z_]{3,40})(?::|$)', text)
    return Refusal(m[1] if m else 'gate_refused', text)


class Session:
    def __init__(self, folder, team, stage, mode, flags, arena, name, floor, ignores, speed):
        self.id, self.folder, self.speed = secrets.token_hex(8), folder, speed
        self.stamp = None          # the newest time stamp of a capture in this session (ns, the clock of the phone)
        self.bases = OrderedDict()   # ID -> whole bytes of the last frames that could be read: a later frame can come as a difference to one of them
        self.seen = {}             # digest of the bytes and of the pixels of every frame that came in this session -> (the call that brought it last, the time stamp of that capture, or None): `_new`
        self.team, self.stage, self.arena, self.floor, self.ignores = team, stage, arena, floor, ignores
        self.mode, self.flags, self.defender, self.icon = mode, flags, name, None
        self.read = False          # work order 138: a read step was recorded for this wave (`_read`, on a frame). Only then the name `defender` says something about the enemy icon
        self.wave, self.turn, self.ended = 1, 0, False
        self.stop = None           # why auto-wave stopped (auto mode only; a phone_texts.Why)
        self.need_step = None      # the wave changed: no plan before the wave step (a Why)
        self.still_full = False    # review 138 round 2 (R2-M1): the last judged move read `the same wave` with an HP bar that was full before and after it. A TEXT only: one line with the next preview plan
        self.looks = 0             # how often the next plan has asked for more captures of a hidden enemy (or of a hidden green grid)
        self.sparked = False       # the last plan asked for more captures because of a spark of a locked rune (issue #185)
        self.said = []             # work order 166: the warnings of a planning picture that asked for more captures; they go with the plan
        self.cut = None            # issue #130: the planning capture (a Shot) that asked for more because something stands in front of one end of an enemy HP bar: `_ends_first`
        self.plan = self.move = None
        self.frames = 0            # frames that came in this session: their IDs are f1, f2, ...
        self.kept = {}             # ID -> (shots, time) of the frames that the next plan can name: the last planning frame, the last settled frame after a move
        self.offered = {}          # plan ID -> (board pixels, end cell) of the plans that the user saw for this board
        self.last = None           # the last judged frame of this wave (auto-wave compares the next planning frame with it)
        self.text = self.text_of = None   # the text reading of the last judged frame, while it runs beside the next plan
        self.last_hp = None        # team HP on that frame
        self.hp_before = False     # issue #152, L2: `last_hp` is from the battle before this one
        self.icon_now = None       # the enemy icon on the last planning frame
        self.played = None         # (board, route) of the last move that was sent
        self.use = 0               # issue #138: the number of the newest `session/rules` with a set that came (`use`, a count of the app)
        self.rules_sign = None     # work order 154: the first sign since the user last said the rules of this wave that the enemy may be another one (a text), or None: `_rules_open`
        self.met = None            # work order 157: the newest frame of this wave on which the enemy of its rules stood (a planning frame, a judged frame, the frame of a read): `_met_another`
        self.unclear = None        # the planning frame after `met` that did not surely show him (`_met_another`)
        self.enemy_read = True     # work order 159: the switch Enemy read of the session start. False (OFF): the service asks nothing about the enemy icon (`_icon_open`, the one place that reads it for the icon)
        self.asked = None          # work order 162: the planning frame for which auto-wave asked `another enemy?` with OFF (`_other_enemy`), until the user has said which enemy it is
        self.read_as = None        # work order 161: (frame ID, board_pane.Look) of the last planning frame that the tools read: the field `reading`
        self.twos = twos.Team()    # work orders 171 and 173: how long 2消 and 轉化 count, for an app that knows it (`start`)
        self.rested = None         # issue #151: (the 2消 that counted in the last move, the frame of the board at rest after it), or None: `_pairs_left`
        self.fell = None           # issue #179: (the name of the last move, its 2消 or None, the green grid, the frame of the board at rest after it) until the next plan has read that board, or None: `_pairs_fit`
        self.fit = twos_fit.Fit()  # and what the last moves of this battle say about the types that clear in twos
        self.told = None           # work order 172: (ID, lines) of the last preview plan: what it said about the last move, until his Go for that plan (`_unread`)
        self.other, self.news = None, []   # work order 172: the planning frame of preview on which another enemy stood, and the line about it for the next preview plan (`_other_enemy`)
        self.stood = None          # for a move that nobody looks at (`_as_auto`): the newest frame that surely showed the enemy of this wave
        self.after = None          # and why auto-wave would have stopped after the last move, until the ticket of a plan or a wave step


class Bridge:
    def __init__(self, runs, *, warm=True, speed=SPEED, speeds=None, clock=None, records=None):
        """RUNS: the folder of the run folders. SPEED: the search of a session that names none. SPEEDS: other solver budgets in the place of SPEEDS (tests and replays: a fixed number of states).
        CLOCK: the clock of every age and time rule (clock.py): the steady clock of this PC, or a clock that a test moves.
        RECORDS (work order 161): the review folder that gets a provisional record for a rune that the owner set and played. Only server.py names one: without it (a test, a replay) nothing is written."""
        self.runs, self.speeds, self.speed, self.clock = Path(runs), dict(SPEEDS, **speeds or {}), speed, clock or clocks.Steady()
        self.seam = seam.Seam(warm=warm, clock=self.clock).install()
        self.reader = seam.warm_up() if warm else None
        self.lock, self.session = threading.Lock(), None
        self.background = ThreadPoolExecutor(max_workers=2)
        self.stages, self.ids, self.searched, self.solved = {}, [], None, None
        self.records, self.later, self.known = records, [], board_pane.Known()
        self.cells, self.look = {}, None   # of the plan request that runs now: the runes that the owner set, and what the tools read on its frame
        self.unlooked = False   # the request that runs now is for a move that nobody looks at (`_nobody_looks`)
        self.spark = False      # its pictures are the answer to a `need` for a spark of a locked rune (issue #185)

    def close(self):
        self._do_later()
        self.background.shutdown(cancel_futures=True)
        self.seam.close()

    # ---- the request ---------------------------------------------------------------------------------------------------------------
    def call(self, name, body, frames, received=None, whole=None):
        """The answer (a dict) of one request. BODY: the JSON object; FRAMES: the frames (frames.Sent, or the bytes of a frame). RECEIVED: when the request came (self.clock). WHOLE: when the last byte of its
        body was there (server.py; None: nobody measured it)."""
        received = self.clock.monotonic() if received is None else received
        handler = {'session/start': self.start, 'session/wave': self.wave, 'session/rules': self.set_rules, 'session/stop': self.end, 'plan': self.make_plan, 'ticket': self.ticket,
                   'confirm': self.confirm, 'result': self.result}[name]
        if not self.lock.acquire(timeout=1.0):
            return dict(refused=Refusal('busy', 'another request of this service is still running', 'fresh_frame').answer())
        try:
            began = time.perf_counter()
            self._do_later()
            self.stages, self.ids, self.searched, self.solved, self.cells, self.look, self.unlooked, self.spark = {}, [], None, None, {}, None, False, False
            self._came(received, whole, frames)
            session = None
            if name != 'session/start':
                session = self._session(body)
            frames = [self._arrive(session, name, f if isinstance(f, frame_heads.Sent) else frame_heads.Sent(f)) for f in frames] if session else []   # before the handler: a frame of a refused request counts as seen
            try:
                answer = handler(session, body, frames, received) if session else handler(body)
            except Refusal as refusal:
                answer = self._refused(session, name, refusal)
            except Exception as error:   # a request that is not valid, or a fault of the service: never a GO, and auto-wave stops
                if session:
                    self._failed(session, name, error)
                raise
            session = session or self.session
            self._with_rules(session, name, answer)
            if name == 'plan':
                self._with_reading(session, body, answer)
            if self.ids:
                answer['frame_ids'] = self.ids
            if self.searched:
                answer['search'] = self.searched
            if frames:
                answer['line'] = self.line
            if name in ('plan', 'confirm', 'result'):
                answer['ms'] = {**{k: round(v * 1000, 1) for k, v in self.stages.items()}, 'total': round((time.perf_counter() - began) * 1000, 1)}
            self._journal(session, name, body, frames, answer)
            return answer
        finally:
            self.lock.release()

    # ---- work order 147: the way of a request, as this PC saw it. For the answer (`line`) and the log only: no rule reads these numbers ------
    def _came(self, received, whole, frames):
        """`line` of the answer: `bytes` = the frames as they came (packed, a difference or whole); `upload_ms` = from the head of the request to the last byte of its body (only when server.py measured
        it). A slow line shows here, and a busy PC does not."""
        self.came = received, received if whole is None else max(received, whole)
        self.line = dict(bytes=sum(len(f.data if isinstance(f, frame_heads.Sent) else f) for f in frames))
        if whole is not None:
            self.line['upload_ms'] = round((self.came[1] - received) * 1000)

    def _way(self, since):
        """Where the time since the ticket (SINCE) went, in words for the log. `line.to_request_ms`: from the ticket to the head of the confirm request (the answer with the ticket on its way, the capture
        and the packing on the phone, the request on its way); then the upload of the body; then every check of the service."""
        received, whole = self.came
        self.line['to_request_ms'] = round(max(0.0, received - since) * 1000)
        return f'the request came {max(0.0, received - since):.3f} s after the ticket, its body took {whole - received:.3f} s, the checks {max(0.0, self.clock.monotonic() - whole):.3f} s'

    def _failed(self, s, name, error):
        s.plan = None
        s.stop = s.stop or Why('fault', f'{name} failed: {type(error).__name__}')
        self._log(s, f'bridge | {name} failed: {type(error).__name__}: {error}')
        self._doubt(s, f'{name} failed')

    def not_valid(self, name, error):
        """A request with the token that server.py could not read (a broken line, an unknown field, a wrong size): it never came to `call`. Auto-wave stops, as after every other 400."""
        with self.lock:
            if self.session and not self.session.ended and name in ('plan', 'ticket', 'confirm', 'result'):
                self._failed(self.session, name, error)
            elif self.session and not self.session.ended:
                self._doubt(self.session, f'{name} was not valid')

    # ---- work order 161: the board pane (board_pane.py; PROTOCOL.md, "The board pane") ----------------------------------------------
    def _with_reading(self, s, body, answer):
        """`reading` in the answer of a plan: a plan, and each refusal of a frame whose cells the tools have read (in this request or in an earlier one that named the same frame). It changes no
        plan and opens nothing: a fault here is a line in the log, and the answer goes without it."""
        frame_id, refused = next(iter(s.kept), None), answer.get('refused') or {}
        if 'need' in answer or frame_id is None or (self.look is None and body.get('frame') != frame_id):   # (the last one: a new picture that was refused before anybody read it)
            return
        began = time.perf_counter()
        try:
            before = s.read_as[1] if s.read_as and s.read_as[0] == frame_id else None
            unknown = [tuple(map(int, cell.split(','))) for cell in refused.get('cells', ())] if refused.get('code') == 'unknown_rune' else ()
            seen = board_pane.together(before, self.look, self.cells, unknown)
            if seen is not None:
                known = self.known.proposals(s.kept[frame_id][0][0].frame, seen, board_answers.review_dir(), self.seam.answers)
                s.read_as = frame_id, seen
                named_now = board_pane.said(refused['text']) if refused.get('code') == 'owner_cell_mark' else {}   # the pane shows the name that the stop has, for this answer
                answer['reading'] = board_pane.field(frame_id, seen._replace(marks={**seen.marks, **named_now}), self.cells, known)
        except Exception as error:
            self._log(s, f'bridge | no reading for the board pane: {type(error).__name__}: {error}')
        self._stage('reading', began)

    def _learn(self, s, p):
        """After a GO for a plan with runes that the owner set: the records for the confirm on the PC (board_pane.write). They wait until the answer has left (`afterwards`): the 3.0 s of the GO run."""
        frame_id, seen = s.read_as or (None, None)
        new = board_pane.to_learn(seen, p['cells']) if seen else {}
        why = ('nobody knows what the PC read there' if not seen else 'every rune that the owner set is what the PC reads itself, or has a mark that the tools name' if not new else
               'this service writes no records' if self.records is None else None)
        if why:
            return self._log(s, f'{p["name"]} | app record | none: {why}')

        tries = [None] * STORE_TRIES

        def write():
            try:
                taken = board_pane.write(self.records, s.folder.name, frame_id, p['frame'], new)
            except FileExistsError:   # issue #159, L4: the PC saves its answers just now. Nothing is stored yet, and the record waits for the end of the next answer
                if not tries:
                    raise
                tries.pop()
                self.later.append((s, write))
                return
            for cell, letter, why in taken:
                self._log(s, f'{p["name"]} | app record | {board_pane.text_of(cell)} {letter} | ' + (f'the store did not take it: {why}' if why else 'stored: it waits for the confirm on the PC'))
            for review, serial in list(self.seam.answers.known):   # the store has changed: its answers are read again now, while the move runs on the phone, and not inside the next plan (1 to 5 s)
                self.seam.answers.KnownStates(review, serial=serial)
        self.later.append((s, write))

    def _do_later(self):
        """What waited for the end of an answer. A fault is a line in the log: a record never stops a move, a call or the service. A work that puts itself back into the list waits for the next time."""
        works, self.later = self.later, []
        for s, work in works:
            try:
                work()
            except Exception as error:
                self._log(s, f'bridge | after the answer: {type(error).__name__}: {error}')

    def afterwards(self):
        """server.py calls this when an answer has left. The next request of the phone waits behind it on the same connection, so nothing of the tools runs beside it. Without this call the work is done
        at the start of the next request."""
        if self.later and self.lock.acquire(timeout=1.0):
            try:
                self._do_later()
            finally:
                self.lock.release()

    def _doubt(self, s, why, sign=True):
        """Work order 138, point 5: the word of the user about the enemy icon (`icon_read`) does not count any more. It was the word about ONE enemy in ONE phase, and WHY says that the enemy, its
        phase or the game may be another one now, or that nobody knows what was played. The next plan judges the icon again and asks. The list of the signs is in PROTOCOL.md (`session/wave`).
        This only takes the word away. Nothing in the service keeps a word that a wave step did not say (`wave`; review 138, H1).

        Work order 154: the ONE function of the signs for both words of the user. With SIGN (every call but the ones named here) the rules of this wave are to check too (`_rules_sign`).
        Not a sign: an act of the user that says the rules itself (a wave step, `session/rules`); a question, an echo or a refusal about a request of the service (rules.NO_SIGN; the
        question about the icon in preview); the hold of auto-wave for a kind of board without a live proof (it is about the board of a frame whose enemy was just judged)."""
        if s.icon is not None:
            self._log(s, f'bridge | icon_read `{s.icon}` is dropped: {why}')
        s.icon = None
        if sign:
            self._rules_sign(s, why)

    def _not_seen_again(self, s):
        """Issue #138, L2: a live frame did not surely show the enemy of the plan (`wave_not_same`), and the service asked for another one (`held`). A plan or a wave step comes in its place: nobody has seen him
        again, so this is the sign that the refusal alone was not (`_refused`). For a move that nobody looks at (`unclear`) the end of the looks and a Go of the user are such an end too (`confirm`)."""
        if s.plan and (s.plan['held'] in ('bar_hidden', 'picture_moves') or s.plan['unclear']):
            self._doubt(s, 'a live frame did not surely show the enemy of the plan, and the next one did not come')

    def _arrive(self, s, name, sent):
        """One frame of a request: its time stamp must be newer than every one before it, a packed frame is rebuilt byte for byte, and the session remembers it. What is wrong is refused by `_decode`."""
        began, data, digest, problem = time.perf_counter(), None if sent.packed else sent.data, None, None
        if sent.stamp is None and s.stamp is not None:
            problem = Refusal('no_stamp', 'The frames of this session have time stamps and this one has none. No touch.', 'fresh_frame')
        elif sent.stamp is not None and s.stamp is not None and sent.stamp <= s.stamp:
            problem = Refusal('old_frame', 'The time stamp of this frame is not newer than the one of an earlier frame of this session: it is no new capture. Capture again. No touch.', 'fresh_frame')
        elif sent.stamp is not None:
            s.stamp = sent.stamp
        if sent.format == 'reduced' and not ACCEPT_2X2:
            problem = problem or self._scaled(sent.format)
        if sent.packed and sent.base is not None and sent.base not in s.bases:
            problem = problem or Refusal('base_gone', f'The service does not have the frame `{sent.base}`: capture again and send the whole frame. No touch.', 'fresh_frame')
        elif sent.packed:
            try:
                data = frame_heads.unpack(sent, s.bases.get(sent.base))
            except frame_heads.NotRebuilt as error:
                problem = problem or Refusal('bad_frame', f'Frame refused: {error}. Capture again and send the whole frame. No touch.', 'fresh_frame')
        if data is not None:   # also when it is refused: it counts as seen
            digest = sha256(data).digest()
            before = self._new(s, digest, name, sent.stamp)
            problem = problem or (self._old(before) if before else None)
        self._stage('decode', began)
        return Arrived(sent, data, digest, problem)

    # ---- work order 157: a screen after a move that shows no board --------------------------------------------------------------------
    @staticmethod
    def _bare(frame):
        """What the board area of FRAME says when no board can be there: `flat` (one colour: a black or a white screen, nothing to read), `dark` (status.board_dim: a banner, a loading or a reward
        screen; not the choice of a skill, whose barred board is dark too: the rule of seam.screen_state), else ''. Of 969 recorded frames after a move 50 are dark: 46 after the last kill, 3 with
        GAME OVER, 1 with the window of a revival (a dialog)."""
        board = drag.board(frame)
        if (board == board[0, 0]).all():
            return 'flat'
        return 'dark' if status.board_dim(frame) and not seam.selection_prompt.read(frame).state else ''

    def _empty(self, data):
        """The picture in the bytes DATA of a frame of the recorder that shows no board (`_bare`), else None. Only for `result`: `seam.decode` refuses a flat board area (`bad_frame`), and in every
        other call that stays so. After a move such a picture is the way a battle ends (2026-12-26: VICTORY, then a black screen), so it is judged and not refused."""
        if data is None or len(data) != drag.RAW_BYTES:
            return None
        frame = drag.raw_frame(data)
        return frame if self._bare(frame) else None

    @staticmethod
    def _scaled(label):
        return Refusal('format_refused', f'A plan, a confirm and a read need a frame with the format `recorder`: the picture that the recorder of the phone made smaller. This one {"says `" + label + "`" if label else "has no format"}. The readers are not proven on native frames and on frames that the app made smaller. No touch.')

    def _planable(self, shot):
        """The frame of a plan, of a confirm or of a read (issue #107) needs the label `recorder`. A frame without a label is never one: nobody said how it was made."""
        if shot.label != 'recorder' and not (ACCEPT_2X2 and shot.label):
            raise self._scaled(shot.label)

    @staticmethod
    def _old(before):
        return Refusal('old_frame', f'This session has seen the same picture before (`{before}`): it is no new capture. Capture again. No touch.', 'fresh_frame')

    @staticmethod
    def _new(s, digest, name, stamp):
        """None for a new capture, else the call that brought these bytes or pixels (DIGEST) before. New: the session has never seen them, or STAMP is newer than the stamp of the last capture that had them.

        Work order 176: on a screen on which nothing moves two captures are equal pixel for pixel, and only the time stamp tells them from ONE capture that came two times. Until then equal pixels were refused with every
        stamp (review 120: a frame had no stamp then). On 2026-12-27 the owner stood in front of a still board, and each plan and each GO was `old_frame` until he began a new session.
        Without a stamp on both of them nobody can tell: no new capture, as before."""
        before, last = s.seen.get(digest, (None, None))
        newer = None not in (stamp, last) and stamp > last
        if newer or last is None:
            s.seen[digest] = name, stamp
        return None if newer else before

    def _session(self, body):
        s = self.session
        if s is None or not isinstance(body.get('session'), str) or not secrets.compare_digest(body['session'].encode(), s.id.encode()) or s.ended:
            raise BadRequest('session: no such session (start one)')
        return s

    def _refused(self, s, name, refusal):
        self._log(s, f'{s.plan["name"] if s.plan else "bridge"} | {name} refused {refusal.code}: {refusal.text}')
        if s.mode == 'auto-wave' and s.stop is None:
            s.stop = Why(refusal.code, f'{name} was refused: {refusal.code}')
            s.stop.phone = refusal.answer()['phone']   # work order 138: `auto.phone` has the words of the refusal (the open question about the icon, what to tap after a picture that was too old)
        if name != 'confirm' and s.plan:   # another refused call came between two live frames: the stop stays
            s.plan['held'] = None
        # Work order 138: every other refusal doubts the enemy or the game. One exception: a refused confirm for which the service asks for another capture of the same screen (`held`). The word then
        # waits for that live frame: its GO shows the enemy of the planning frame, every other answer to it comes here again, and auto-wave has stopped until then (no plan without a wave step).
        if refusal.code not in rules.KEEPS_WORD and not (name == 'confirm' and s.plan and s.plan['held']):
            self._doubt(s, f'{name} was refused: {refusal.code}', sign=refusal.code not in rules.NO_SIGN)   # (work order 154: a sign for the rules of the wave too, but a question or an echo)
        answer = dict(refused=refusal.answer(), auto=self._auto(s))
        if name == 'confirm' and s.plan and s.plan['held']:   # the plan stays open for one more live frame, and only that one can clear the stop
            answer['again'] = self._again(s.plan['held'], s.plan['tries'], TRIES)
        return dict(go=False, **answer) if name == 'confirm' else answer

    def _auto(self, s, why=None):
        """The word of the service about the next turn of auto-wave (None in preview). After a stop with its code and its short text. WHY: a reason to wait that is no stop."""
        if s.mode != 'auto-wave':
            return None
        why = s.stop or s.need_step or why
        return dict(may_continue=why is None and s.move is None, reason=why, **(dict(code=why.code, phone=getattr(why, 'phone', None) or phone_text(why.code)) if why else {}))

    @staticmethod
    def _again(code, n=None, of=None):
        """The answer `again` (work order 130): the service wants another capture of the same screen, and why. N of OF: which one this is; without them there is no fixed number."""
        wait, _, phone = wave_look.AGAIN[code]
        return dict(code=code, phone=phone, after_ms=wait, **({'try': n, 'of': of} if of else {}))

    def _stage(self, name, started):
        now = time.perf_counter()
        self.stages[name] = self.stages.get(name, 0) + now - started
        return now

    def _log(self, s, text):
        with (s.folder / 'actions.log').open('a', encoding='utf-8') as out:
            print(datetime.now().astimezone().isoformat(), '|', ' '.join(text.split()), file=out)

    def _journal(self, s, name, body, frames, answer):
        if s is None:
            return
        row = dict(time=datetime.now().astimezone().isoformat(), call=name, request={k: v for k, v in body.items() if k != 'session'},
                   frames=[dict(bytes=len(f.sent.data), **{k: v for k, v in (('format', f.sent.format), ('stamp', f.sent.stamp), ('base', f.sent.base)) if v is not None}, sha256=f.digest.hex()[:16] if f.digest else None) for f in frames], answer={k: v for k, v in answer.items() if k != 'session'})
        with (s.folder / 'bridge.jsonl').open('a', encoding='utf-8') as out:
            out.write(json.dumps(row, ensure_ascii=False) + '\n')

    # ---- session -------------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _flags(body, team, default=None):
        """The `flags` of a request, else DEFAULT. TEAM (twos.Team, work order 171): what the app of this session knows; a rule for one turn is refused in another one."""
        flags = rules.check_flags(body.get('flags', default or {}))
        if why := team.refuses(flags):
            raise BadRequest(why)
        return flags

    def _wave_rules(self, body, team, old=None):
        """(mode, flags, defender) of a session start or a wave step. TEAM: as in `_flags`."""
        mode = body.get('mode', old.mode if old else None)
        if mode not in MODES:
            raise BadRequest('mode: preview or auto-wave')
        flags = self._flags(body, team, None if not old or body.get('step') != 'same' else old.flags)
        cells = [f for f in rules.ONE_BOARD if f in flags]
        if mode == 'auto-wave' and cells:
            raise BadRequest(f'flags: {cells[0]} names cells of one board: not a rule of a wave in auto-wave')
        name = body.get('defender', old.defender if old and body.get('step') == 'same' else None)
        if name is not None:
            if not isinstance(name, str) or not 1 <= len(name) <= 80 or '=' in name:
                raise BadRequest('defender: a name of the defender list, or unlisted')
            try:
                defender_list.next_lines(None, name)
            except defender_list.ListError as error:
                raise BadRequest(f'defender: {error}') from error
        return mode, flags, name

    def start(self, body):
        stay, turned, long = body.get('twos_stay', False), body.get('turned_runes', False), body.get('long_list', False)   # work orders 171, 173 and 177: only an app that takes the set of the rules from each answer says it
        if not isinstance(stay, bool):
            raise BadRequest('twos_stay: true or false')
        if not isinstance(turned, bool) or (turned and not stay):
            raise BadRequest('turned_runes: true or false; it needs twos_stay')
        if not isinstance(long, bool) or (long and not turned):
            raise BadRequest('long_list: true or false; it needs turned_runes')
        knows = twos.Team(stay, turned, long)
        mode, flags, name = self._wave_rules(body, knows)
        team, stage = body.get('team'), body.get('stage', '')
        if team is not None and not (isinstance(team, str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,47}', team)):
            raise BadRequest('team: the ID of a team profile')
        if not isinstance(stage, str) or len(stage) > 200:
            raise BadRequest('stage: a text of at most 200 characters')
        arena, ignores = body.get('arena', False), body.get('use_team_ignores', False)
        if not isinstance(arena, bool) or not isinstance(ignores, bool) or (ignores and not team):
            raise BadRequest('arena and use_team_ignores: true or false; use_team_ignores needs a team')
        floor = body.get('hp_floor', HP_FLOOR)
        if type(floor) is not int or not HP_FLOOR <= floor <= 100:
            raise BadRequest(f'hp_floor: {HP_FLOOR} to 100 percent')
        speed = body.get('speed', self.speed)
        if speed not in tuple(self.speeds):
            raise BadRequest('speed: ' + ' or '.join(self.speeds))
        asks = body.get('enemy_read', True)   # work order 159: ON for each client that does not say it (the stricter reading)
        if not isinstance(asks, bool):
            raise BadRequest('enemy_read: true or false')
        if team:
            try:
                team_profile.for_tools(team, False)
            except ValueError as error:
                raise BadRequest('team: ' + re.sub(r'\s*\([^()]*[\\/][^()]*\)', '', str(error))) from error   # without the path of the file
        folder = self.runs / f'{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}'
        folder.mkdir(parents=True)
        if self.session:
            self._finish(self.session)
        s = self.session = Session(folder, team, stage, mode, flags, arena, name, floor, ignores, speed)
        s.enemy_read, s.twos = asks, knows
        off = {} if asks else dict(enemy_read=False)   # with ON the answer and the line of the log are those of before work order 159
        self._log(s, f'bridge | session start | mode={mode} speed={speed} team={team or "-"} arena={arena} {"enemy_read=off " if off else ""}{"twos_stay " if stay else ""}{"turned_runes " if turned else ""}{"long_list " if long else ""}stage={json.dumps(stage, ensure_ascii=False)}')
        return dict(session=s.id, wave=s.wave, mode=mode, speed=speed, **off, auto=self._auto(s), limits=dict(capture_age_ms=int(drag.MAX_CAPTURE_AGE * 1000), settle_ms=int(SETTLE_S * 1000)))

    def wave(self, s, body, frames, _received):
        """The step that the user makes: `next` (another wave, its own rules) or `same` (the user looked: it is still this wave). With `defender` it is also the read step of the arena.

        `icon_read` is the word of THIS step (review 138, H1; as before work order 138): a step that does not say it has no word, whatever an earlier step said. The first version of work order
        138 kept the word over a step `same` that left it out. But a client can drop its own word at a sign that the service never sees (the app of work order 137: a Stop of the user, who can
        play by hand after it; an answer that was lost; a fault of the app), and its only way to say so is to leave the field out of its next step. The service only takes the word away between
        two steps (`_doubt`); it never keeps one. A client that wants the service to keep the word must say that in the step (no such field exists)."""
        step = body.get('step')
        if step not in ('next', 'same'):
            raise BadRequest('step: next or same')
        icon = body.get('icon_read')
        if icon is not None and (not isinstance(icon, str) or len(icon) > 80):
            raise BadRequest('icon_read: the label of the enemy icon that a plan answer named')
        if step == 'same' and not frames and s.need_step and s.need_step.code == 'battle_over':
            # Review 157, M1: `still this wave` made the service forget the end, and Auto played on in the next battle, with `total most` of the old one: a client whose answer with the end was lost, and
            # the app of before work order 157, whose Auto and Yes send this step. Only `next` leads on. In the arena the read of the next defender does too: it is a look at the enemy of now.
            raise self._ended(s)
        self._not_seen_again(s)
        sign = s.rules_sign   # work order 154: a step says nothing about the rules unless it names them (below)
        self._pair_apart(s, body.get('flags'))
        mode, flags, name = self._wave_rules(body, s.twos, s)
        named_now = body.get('defender') is not None
        if len(frames) > 1 or (frames and not named_now):
            raise BadRequest('frames: one frame, only with the defender that was read')
        if named_now and not frames:
            raise Refusal('read_not_recorded', 'a defender is recorded on a frame of its settled battle screen only, and the step has no frame.' + READ_HINT, 'fresh_frame')
        read, seen = self._read(s, body, name, frames[0]) if frames else (None, None)   # a read that is not recorded changes nothing below
        if not icon:   # also the empty text
            self._doubt(s, f'a wave step `{step}` that does not say it', sign=False)   # (work order 154: a step is an act of the user, no sign for the rules: below)
        stays = s.twos.next(s.flags, self._over_now(s)) if step == 'next' else {}   # work orders 171 and 173: the 2消 and the 轉化 of the battle
        if 'flags' in body:   # he said the whole set
            s.twos.said(s.flags if step == 'same' else {}, flags)
        elif step == 'next':
            flags = stays
        elif s.move:   # a move that nobody judged can have used `1 turn` up: nobody knows it
            self._turn_used(s, None)
        ended = self._over_now(s)
        s.hp_before = s.hp_before or ended
        s.mode, s.flags, s.defender, s.icon = mode, flags, name, icon or None
        s.read = bool(read) or (s.read and step == 'same')   # a step `next` without a read: the next enemy was not read
        s.wave += step == 'next'
        if s.move:
            self._exit_line(s, 3, 'no judged frame after the move: the user made a wave step')
        s.stop = s.need_step = s.plan = s.move = s.last = s.played = s.text = s.after = None
        s.looks, s.said, s.cut = 0, [], None
        if ended and step == 'same' and flags and 'flags' not in body and not self._rules_open(s):   # issue #152, L9: the read of the next defender. (Open rules have their own line, with their names)
            s.said = [phone_texts.OLD_RULES.format(self._line(s))]
        s.rested = s.rested if step == 'same' else None
        s.fell, s.fit = (s.fell, s.fit) if not ended else (None, twos_fit.Fit())   # another battle can have another team
        if step == 'next' or read:   # the user said that a new enemy stands there, or read it: the line about a bar that is still full is answered
            s.still_full, s.told = False, None
        if read:   # as with spin.sh, the next move has its own capture after the read; auto-wave compares it with the frame that was read
            s.kept, s.last = {}, read.pop('frame')
        # Work order 154: the rules of a wave are to check after a sign until the user says them again. A step `next` starts a new wave with its own rules, and a step that names `flags` says
        # them (`Use rule` of the app of work order 132). A step `same` without flags is the word `it is still this wave`: it is no look at the rules, whatever else it dropped above.
        s.rules_sign = None if step == 'next' or 'flags' in body else sign
        s.met = s.last if read else None if step == 'next' else s.asked if 'flags' in body else s.met   # work order 157: with new rules the enemy that stands there now is the one that they are for
        if step == 'next' or read or 'flags' in body:   # work order 162: the answer to `another enemy?` (`_other_enemy`): these rules are for the enemy of THAT frame. A step `same` that names no flags is none
            s.asked = s.unclear = s.stood = None
            s.other, s.news = None, []
        self._log(s, f'bridge | wave step {step} | wave={s.wave} mode={s.mode} flags={json.dumps(s.flags)} defender={s.defender or "-"} icon_read={s.icon if s.icon is not None else "-"}')
        # work order 138, points 2 and 3: the answer of a read says how the service reads the icon of that frame against the rules that count now, and which entries of the defender list fit it
        more = dict(read=read, icon=self._icon_field(s, seen, s.flags), choices=rules.defender_choices(seen, self._own(s))) if read else {}
        return dict(wave=s.wave, mode=s.mode, flags=s.flags, **more, auto=self._auto(s))

    @staticmethod
    def _own(s):
        """Work order 177: the options that a key of another row says for each app of before, and that have a row of their own in the panel of THIS app (options.own_rows)."""
        return options.own_rows(**s.twos.asks)

    @staticmethod
    def _as_client(s, flags):
        """FLAGS as the app of this session has them after an answer: in the form of its panel (`rules_now.flags`), or as they were sent for an app that does not read that field."""
        return options.shown(flags, **s.twos.asks) if s.twos.on else flags

    def _line(self, s, flags=None):
        """`rules.line` for the rules FLAGS (else those that count): one line for one set, as the app of this session has it (`_as_client`)."""
        return options.line(self._as_client(s, s.flags if flags is None else flags), **s.twos.asks)

    @staticmethod
    def _pair_apart(s, flags):
        """Work order 166 (review 158, L2): two rules of a wave step that cannot go together are refused with the words of the pair, as in `session/rules`. Before, L shapes beside another rule were status
        400 with a text for programmers, and any other pair was taken: the solver then refused each plan."""
        broken = options.apart(flags, **s.twos.asks) if isinstance(flags, dict) and all(isinstance(value, str) for value in flags.values()) else None
        if broken:
            raise Refusal('rules_refused', f'{broken.text}. Nothing changed', cells=[], more=dict(option=broken.option))

    def _read(self, s, body, name, data):
        """The read step of the tools, `status.py --capture --run DIR --defender NAME`: status.wave_signal decides and records it. Nothing else in the bridge records a read."""
        self._device(body)
        shot = self._decode(s, data)
        self._planable(shot)   # issue #107: auto-wave compares the next picture with this one, and its icon goes into the answer. Nobody has shown that the two are the same for a picture in another scaling
        frame = shot.frame
        found = turn.scan(frame, self._reader())
        state = seam.screen_state(frame, found)
        signal, lines = status.wave_signal(s.folder, frame, None, found, state, read=name, arena=True)
        seen = defender.read(frame)
        label = seen.label if state == 'battle' else None
        self._log(s, 'bridge | ' + status.line(found, state=state, enemy_hp=enemy.hp_text(frame) if state == 'battle' else None, wave_info=signal, defender=label))
        missed = next((text for text in lines if text.startswith('READ_NOT_RECORDED')), None)
        if missed:
            raise Refusal('read_not_recorded', missed + READ_HINT, 'fresh_frame', cells=[])
        return dict(defender=name, signal=signal, icon=label, lines=lines + defender_list.next_lines(label, name)[0], frame=frame), seen

    @staticmethod
    def _arena(s, frame):
        """The arena rule of the tools: --arena or --defender was given, or FRAME shows the mark of the arena."""
        return s.arena or bool(s.defender) or wave_change.arena_seen(frame)

    def _finish(self, s):
        if s.move:
            self._exit_line(s, 3, 'no judged frame after the move: the session ended')
        s.ended = True
        self._log(s, 'bridge | session stop')

    def end(self, s, _body, _frames, _received):
        self._finish(s)
        return dict(stopped=True, folder=s.folder.name)

    # ---- the rules of a wave (work order 154; PROTOCOL.md, "The options") -----------------------------------------------------------
    def options(self, **knows):
        """`options` of `GET /v1/options`: the choices that an app can show, from the one table (options.py). The team list is read at each call. KNOWS: the words behind the `?` (server.LISTS), as in options.listing."""
        return options.listing(self.speed, **knows)

    @staticmethod
    def _rules_open(s):
        """True when the rules of this wave are to check: a sign came since the user last said them (`_rules_sign`), and the wave has a rule about the enemy (options.enemy). A plain wave and a
        wave with only rules about the path are never open. Work order 171: so is a wave whose 2消 or 轉化 was said in another battle (twos.Twos.look)."""
        return s.rules_sign is not None and options.enemy(s.flags) or bool(s.twos.check)

    @staticmethod
    def _over_now(s):
        """The service saw the battle end, and the user has not made the step `next` yet (work order 157)."""
        return s.need_step is not None and s.need_step.code == 'battle_over'

    @staticmethod
    def _rules_sign(s, why):
        """A sign that the enemy may be another one or in another phase, or that nobody knows what was played (`_doubt` calls this: the signs are those that take the word about the enemy icon
        away). The rules of the wave stay as they are: they are never dropped in silence. The first sign is kept as the reason."""
        if s.rules_sign is None:
            s.rules_sign = ' '.join(str(why).split())[:200]

    def _rules_check(self, s):
        """auto-wave: no plan and no GO while the rules of this wave are to check. Only an accepted `session/rules` (the same set, or another) or a wave step that names `flags` ends it."""
        if self._rules_open(s):
            said, why = f'{s.twos.named(s.flags)} was set for another battle: {s.twos.check}' if s.twos.check else f'and since he said them: {s.rules_sign}', None
            if s.twos.check:
                why = Why('rules_check', said)
                why.words = phone_texts.OTHER_BATTLE.replace('2\u6d88', s.twos.named(s.flags))
            raise Refusal('rules_check', f'the rules of this wave ({self._line(s)}) are the word of the user about ONE {"battle" if s.twos.check else "enemy"}, {said}. Auto-wave does not play '
                          'before he has looked at them: send them again with session/rules (the same set, or another), or make a wave step with flags', cells=[], why=why)

    def _rules_warning(self, s):
        """Preview: the first line of `warnings` when the rules of this wave are to check. The user sees the path and taps Go himself."""
        why = f'another battle has begun: check {s.twos.named(s.flags)}' if s.twos.check else 'the enemy may have changed'   # (the app shows the end of it: "Another battle: check 轉化")
        return [f'rules to check ({self._line(s)}): {why}'] if self._rules_open(s) else []

    def _with_rules(self, s, name, answer):
        """The rules that count, in the answers of a session start, a wave step, `session/rules`, a plan and a result (also in a refusal): `{line, open}`. LINE: the rules in at most 40
        characters, made here (options.line), so that an app needs no table. OPEN: they are to check (`_rules_open`). The name is `rules_now` in each of these answers. `rules` has the same
        object where no answer of before had that name; a plan answer keeps its long list `rules` of every option that the solver got. A refused confirm has `rules_now` too."""
        if s is None or name not in ('session/start', 'session/wave', 'session/rules', 'plan', 'result') and not (name == 'confirm' and 'refused' in answer):
            return
        answer['rules_now'] = dict(line=self._line(s), open=self._rules_open(s))   # (review 153, L11: also in a refused confirm, which can be the sign)
        if s.twos.on:   # work order 171: the service changes the rules by itself here (a turn is used up, 2消 stays), so each answer has the SET too, and what the next wave step does with it. (Work order 177: in the form of the list of this app. A call of before can have said a rule otherwise)
            stays = s.twos.stays(s.flags, self._over_now(s))
            ends = self._line(s, {name: value for name, value in s.flags.items() if stays.get(name) != value})
            answer['rules_now'].update(flags=dict(self._as_client(s, s.flags)), stays=stays, ends=None if ends == options.PLAIN else ends)
        if name not in ('plan', 'confirm'):
            answer['rules'] = dict(answer['rules_now'])

    def set_rules(self, s, body, _frames, _received):
        """`session/rules`: the WHOLE set of the rules of this wave, all or nothing. It is the look of the user at the rules, and never the word `it is still this wave`: it clears no stop,
        no `need_step`, no open move and no last judged frame (a wave step `same` does all of that). Without `flags` it changes nothing and answers with the rules that count.

        An accepted set: the rules of the wave; the open plan is void (its ticket gets `plan_gone`), also when the set is the one of before; the word about the enemy icon is gone (it was `no
        rule beside THESE rules`); the rules are not to check any more; in auto-wave a stop `rules_changed` (only a wave step starts auto-wave again, as after every stop).
        An app that sends `wave` and `use` with its set says which Use it is: one that comes after a newer one, or for another wave, is refused before all else (issue #138, L3: the app gave up on it, and
        the network delivered it later).
        A refusal changes no rule and no plan: `options_changed`, `result_missing`, `wave_step`, `rules_refused`, in this order. As every refusal that is not in rules.KEEPS_WORD it stops
        auto-wave and takes the word about the icon away (an app drops its own word at a code that its list does not keep)."""
        flags, version, wave, use = body.get('flags'), body.get('options'), body.get('wave'), body.get('use')
        if version is not None and (not isinstance(version, str) or len(version) > 64):
            raise BadRequest('options: the version of the list of options (GET /v1/options)')
        if flags is None:
            return dict(wave=s.wave, mode=s.mode, flags=s.flags, auto=self._auto(s))
        try:
            options.valid(flags)
        except ValueError as error:
            raise BadRequest(str(error)) from error
        if (wave, use) != (None, None):
            if not (type(wave) is type(use) is int and min(wave, use) > 0):
                raise BadRequest('wave and use: two whole numbers from 1 (the wave that the app shows, and a count that grows with each Use)')
            late, s.use = wave != s.wave or use <= s.use, max(use, s.use)
            if late:
                why = Why('rules_refused', f'this set of rules (use {use}, wave {wave}) is not the newest word of the user: the newest use is {s.use}, and it is wave {s.wave}')
                why.words = phone_texts.LATE_USE
                raise Refusal('rules_refused', f'{why}. Nothing changed', cells=[], why=why)
        if version != self.options(**s.twos.asks)['version']:
            raise Refusal('options_changed', 'options: this is not the version of the list that the service has now (GET /v1/options gives it). Nothing changed', cells=[])
        if s.move:
            raise Refusal('result_missing', 'the last move was sent and no settled frame after it was judged: the rules of the wave cannot change before that. Nothing changed', cells=[])
        if s.need_step:
            raise Refusal('wave_step', f'{s.need_step}. The rules come after the wave step (`next`: the rules of the new wave). Nothing changed', cells=[], why=s.need_step)
        try:
            flags = options.check(flags, **s.twos.asks)
        except options.NotTaken as error:
            why, named_ = Why('rules_refused', error.text), options.title(error.option, s.twos.asks)
            if named_:
                why.words = f'The PC does not take this rule: {named_}. The rules did not change.'
            raise Refusal('rules_refused', f'{error.text}. Nothing changed', cells=[], why=why, more=dict(option=error.option)) from error
        s.twos.said(s.flags, flags)
        void, s.flags, s.plan, s.rules_sign, s.met, s.asked, s.unclear, s.stood = s.plan, flags, None, None, None, None, None, None
        s.other, s.news = None, []
        self._doubt(s, 'the rules of this wave were said again (session/rules)', sign=False)
        if s.mode == 'auto-wave':
            s.stop = s.stop or Why('rules_changed', 'the user said the rules of this wave again: a wave step starts auto-wave again')
        self._log(s, f'bridge | rules | wave={s.wave} mode={s.mode} flags={json.dumps(s.flags)} line={json.dumps(self._line(s), ensure_ascii=False)}' + (f' | the plan {void["name"]} is void' if void else ''))
        return dict(wave=s.wave, mode=s.mode, flags=s.flags, auto=self._auto(s))

    # ---- plan ----------------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _device(body):
        """What drag.device_ready and drag.capture_ready ask the phone; the app reads it before each frame."""
        device = body.get('device')
        if not isinstance(device, dict):
            raise BadRequest('device: {awake, game_foreground, display}')
        if device.get('awake') is not True:
            raise Refusal('phone_state', 'Phone is not awake. No touch.')
        if device.get('game_foreground') is not True:
            raise Refusal('phone_state', 'Game is not in the foreground. No touch.')
        if device.get('display') != '1080x2340':
            raise Refusal('phone_state', 'Expected a current 1080x2340 primary display. No touch.')

    def _decode(self, s, arrived, after=False):
        """The Shot of one frame of this request. A capture that came before (in any call, also in a refused one) is no new one: `_arrive` asks for its time stamp and its bytes, and here the pixels of a PNG are asked for (`_new`).
        AFTER (work order 157, `result` only): a frame of the recorder without a board is taken too (`_empty`)."""
        began = time.perf_counter()
        s.frames += 1
        self.ids.append(f'f{s.frames}')
        try:
            if arrived.problem:
                raise arrived.problem
            empty = self._empty(arrived.data) if after else None
            raw, frame, kind = seam.decode(arrived.data) if empty is None else (bytes(arrived.data), empty, 'raw')
            before = None if kind == 'raw' else self._new(s, sha256(raw).digest(), s.seen[arrived.digest][0], arrived.sent.stamp)   # the bytes of a raw frame are its pixels, and `_arrive` has asked
            if before:
                raise self._old(before)
            said = arrived.sent.format
            if said is not None and said != {'raw': said if said == 'reduced' else 'recorder', 'screencap': 'screencap'}.get(kind, 'png'):
                raise seam.BadFrame(f'the head says {said}, the bytes are {kind}')
            s.bases[self.ids[-1]] = arrived.data
            while len(s.bases) > BASES:
                s.bases.popitem(last=False)
            if board_pane.square(frame):   # work order 161: the pane has no veil, so a picture of it would read as a board. Each frame of plan, confirm, result and session/wave comes here
                raise Refusal('overlay_on_frame', 'the square of a window of the app (the board pane or the panel of the rules) is on the picture: it is no picture of the game alone. No touch.', 'fresh_frame', cells=[])
            if plan_result.square(frame):   # work order 172: the same for the line at the top of the screen, the one window that stays there during a move
                text = 'the line of the app at the top of the screen is on the picture: it is no picture of the game alone. No touch.'
                raise Refusal('overlay_on_frame', text, 'fresh_frame', cells=[], why=Why('line_on_frame', text))
            return Shot(raw, frame, said if said == 'reduced' else kind, said, arrived.sent.stamp)
        except (seam.BadFrame, ValueError, cv2.error) as error:
            raise Refusal('bad_frame', f'Frame refused: {error}. No touch.', 'fresh_frame') from error
        finally:
            self._stage('decode', began)

    def make_plan(self, s, body, frames, received):
        cells = board_pane.cells_of(body)   # work order 161: the runes that the owner set on the picture `frame`. A field that is not valid: ValueError, status 400
        self._not_seen_again(s)
        earlier, s.plan = s.plan, None
        if body.get('wave_step') is not None:
            if not isinstance(body['wave_step'], dict):
                raise BadRequest('wave_step: an object')
            if 'defender' in body['wave_step']:   # as a --defender on a move of spin.sh: an app that always sends it would pass every wave
                raise BadRequest('wave_step: the read of a defender is a step of its own: session/wave with its frame')
            self.wave(s, body['wave_step'], (), received)
        flags = self._flags(body, s.twos)
        if s.mode == 'auto-wave' and flags:
            raise Refusal('auto_flags', 'auto-wave plays every turn with the flags of the wave: set them with a wave step')
        if s.mode == 'auto-wave' and cells:
            raise Refusal('preview_only', 'a rune that the owner sets is his word about one picture, and he looks at its path before Go: preview only', cells=[])
        self.cells, self.unlooked = cells, self._nobody_looks(s, body)
        self.spark, s.sparked = s.sparked and len(frames) > 1, False   # (the answer to a `need` has two frames or more)
        if self.unlooked and (cells or body.get('frame') is not None or body.get('exclude')):
            raise BadRequest('nobody_looks: only a plan on new pictures, without cells and without exclude')
        if self.unlooked and len(frames) == 1:   # a new tap on Plan (the answer to a `need` has two frames or more): it has its own looks, as a tap on Auto after its wave step
            s.looks, s.cut = 0, None
        self._device(body)
        known = body.get('frame')
        if known is None:
            if not 1 <= len(frames) <= 5:
                raise BadRequest('frames: 1 to 5 frames, or `frame`: the ID of a frame')
            shots = [self._decode(s, f) for f in frames]
        else:
            if frames or not isinstance(known, str):
                raise BadRequest('frame: the ID of a frame, without frames')
            if known not in s.kept or self.clock.monotonic() - s.kept[known][1] > drag.ATTEMPT_SECONDS:
                raise Refusal('frame_gone', f'only the last planning frame and the last settled frame after a move can be named, for {drag.ATTEMPT_SECONDS:.0f} s: send a new planning frame', 'new_plan')
            shots, received = s.kept[known]   # its own time: the live frame of the confirm must be 0.8 s younger than IT
        for shot in shots:
            self._planable(shot)
        if len({shot.kind in NATIVE for shot in shots}) > 1:
            raise Refusal('bad_frame', 'The frames of one plan must have one size. No touch.', 'fresh_frame')
        s.kept = {self.ids[0] if self.ids else known: (shots, received)}   # also when the plan is refused: after the step of the user it can be named
        try:
            warnings, shots = self._before_plan(s, shots, body)
        except Refusal as refusal:
            if not refusal.look or len(shots) > 1 or s.looks:
                raise
            s.looks += 1   # once for each plan: more captures of the same screen in one request, as for GO and END marks
            self._log(s, f'bridge | plan looks again: {refusal.look}: {refusal.text}')
            wait, most, phone = wave_look.AGAIN[refusal.look]
            return dict(need=dict(frames=most, gap_ms=wait, code=refusal.look, phone=phone, why=refusal.text), auto=self._auto(s))
        merged = rules.check_flags({**s.flags, **flags})
        # A rune that the owner set is his word about the pixels of ONE picture, the one that he looked at (work order 161). So with CELLS no other picture goes in front of it and none is asked for (work order
        # 166 does both under the green grid): there the tools refuse the set runes at once (`grid_with_mark`), and a board without the grid is planned on his picture.
        front = shots[0].frame
        shots, fault = (shots, None) if cells else self._grid_first(s, shots, merged)
        if shots[0].frame is not front:   # issue #152, REL2-L3 (preview only): `_before_plan` has compared and kept the picture that stood in front. The one that is planned is compared too, else the judged frame after the move is not known as the enemy of this wave (`_judge`)
            self._met_another(s, shots[0].frame)
            self._other_enemy(s, shots[0].frame)
        if fault and self._may_look(s, body, shots):
            return self._look_again(s, *fault, warnings)
        warnings, s.said = s.said + warnings, []
        s.looks, frame = 0, shots[0].frame
        s.kept = {name: (shots, received) for name in s.kept}
        moving = [cell for cell in cells if cell in self._by_lock(frame)] if cells else []
        if moving:   # issue #194, L2: before the search. Such a path came, and then each Go was refused with `board_changed`
            raise Refusal('owner_cell_lock', 'the light of a locked rune moves over the runes beside it, and a rune that the owner set must show the same pixels before the touch: '
                          + ' '.join(f'{x},{y}' for x, y in moving), cells=moving)
        try:
            ends = self._ends(s, body.get('exclude'), merged, frame)
        except Refusal as refusal:
            s.plan = earlier if refusal.code == 'no_alternative' else None
            raise
        icon = self.background.submit(defender.read, frame)   # beside the readings of the board. Auto-wave judges it before the search (work order 138, point 4: `_run_plan`)
        name = f't{s.turn + 1:03d}'
        s.turn += 1
        if ends:   # another plan: the solver option that keeps a route from ending on a cell; every rule and check stays
            merged['--no-end-cell'] = '+'.join(dict.fromkeys([*merged.get('--no-end-cell', '').split('+'), *(f'{x},{y}' for x, y in ends)])).strip('+')
        options = [f'{k}={v}' for k, v in rules.typed(merged).items()]
        if not set(merged) & {'--combo-policy', *rules.PINS}:
            options.append('--combo-policy=auto')      # the default of spin.sh and turn.py
        if s.team:
            options += [f'--team={s.team}'] + (['--use-team-ignores'] if s.ignores else [])
        options += (['--arena'] if s.arena else []) + ([f'--defender={s.defender}'] if s.defender else [])
        search, second = map(lambda o: o if o is None else list(o), self.speeds[s.speed])
        self._log(s, f'{name} | guarded spin {" ".join(options)} | {name}.log')
        try:
            until = self.came[0] + SEARCH_END_S   # one limit for both passes
            try:
                answer = self._run_plan(s, name, options, search, s.speed, merged, flags, shots, received, icon, until)
            except Refusal as refusal:
                if refusal.code != 'no_plan' or second is None or self._looked_at_all(self._log_text(s, name)) or 'ABORT=first-wave-no-too-few' in refusal.text:   # (the last one is a count of the board: `_clears`)
                    raise
                name = f't{s.turn + 1:03d}'   # no plan inside the short search: the same frame once more with the search time of the tools
                s.turn += 1
                self._log(s, f'{name} | guarded spin {" ".join(options)} | {name}.log')
                answer = self._run_plan(s, name, options, second, f'full after {s.speed}', merged, flags, shots, received, icon, until)
        except Refusal as refusal:
            if refusal.code == 'unknown_rune' and not cells and self._may_look(s, body, shots) and refusal.cells and set(refusal.cells) <= self._by_lock(frame):
                s.sparked = True
                return self._look_again(s, 'lock_sparkle', refusal.text, warnings)
            if refusal.code == 'owner_cell_mark' and not (board_pane.box_helps(refusal.text) and any(cells.get(cell, ('', False))[1] for cell in refusal.cells)):   # work order 161: `Tap Don't touch` is not true for a cell that has it already, nor for a mark that this box does not open
                refusal.why = Why('owner_cell_closed', refusal.text)
            elif refusal.code == 'unknown_rune' and (board_pane.no_word_helps(self.look, refusal.cells) or set(refusal.cells) & self._by_lock(frame)):   # the text says at once that the board pane does not help
                refusal.why = Why('unknown_closed', refusal.text)
            elif refusal.code == 'grid_with_mark' and cells:   # with set cells this stop is always about them (spin_one.take_grid, before any reader): the text of the tool speaks of a mark
                refusal.why, refusal.cells = Why('owner_cell_grid', refusal.text), list(cells)
            elif refusal.code == 'no_plan' and self._time_ended(self._log_text(s, name)):
                refusal.why = Why('no_plan_time', refusal.text)   # (a reason that the solver has proven keeps its own words: phone_texts.own comes first)
            if ends and refusal.code == 'no_plan':
                s.plan = earlier   # the plan that the user saw is still open
                raise Refusal('no_alternative', 'no other plan with another end cell meets the rules of this wave: ' + refusal.text, cells=ends) from refusal
            raise self._with_choices(s, refusal, frame, merged, icon.result())
        if 'plan' in answer:
            s.offered[answer['plan']] = drag.board(frame).tobytes(), tuple(s.plan['path'][-1])
            if ends:
                next(r for r in answer['rules'] if r['rule'] == '--no-end-cell')['source'] = 'another plan: not the end cell of an earlier one'
            try:
                about, answer['icon'] = self._icon(s, icon.result(), merged)
                if s.plan['first_live'] and s.mode == 'auto-wave':   # work order 138, point 5: every stop of auto-wave takes the word about the icon away, this one too (after the icon was judged with it)
                    self._doubt(s, 'auto-wave stopped for a kind of board without a live proof', sign=False)   # (work order 154: no sign for the rules: the stop is about the board of this frame, whose enemy was just judged)
                text, runes = self._join_text(s), self._rune_lines(answer)
                answer['warnings'] = (([first_live.warning(s.plan['first_live'])] if s.plan['first_live'] else []) + self._grid_lines(s.plan['call'], merged) + board_pane.warning(cells)
                                      + warnings + about + text)
                # Review 138 round 2 (R2-M1), a TEXT only: the last judged move read `the same wave` with an HP bar that was full before and after it. A kill in ONE move with a next enemy
                # behind it (the same bar place, a small picture) reads so too, and this path is then a path for the NEW enemy. One more line, the LAST one (the first line can belong to
                # another sentence that a client reads by its place), one time: with the first plan after that move, in preview. It changes nothing that is played or asked.
                full, s.still_full = s.still_full, False
                full = [phone_texts.WAS_FULL if self._lower(s, frame) else phone_texts.STILL_FULL] if full else []
                if s.mode == 'preview':
                    answer['warnings'] += full
                # Work order 154: the FIRST line, when the rules of the wave are to check (after `_join_text`: it can be the sign). The app of work order 153 reads this sentence by its place:
                # it drops `warnings[0]` exactly when `rules_now.open` is true. So nothing stands in front of it, and the line of order 138 round 3 above stays the last one.
                # Work order 179: directly behind it, so directly behind the combos on the bar, the chances and the count of a wish (`火 stays 79%`, `<= 4 holds 97%`, `水火 14/16`). They are short, and the bar cuts the end
                # of a long line: behind the sentence of a first live kind nobody saw them.
                # Work order 171: then what became of 2消 for one turn: in front of the long sentence of the first live kind, which is cut at the end of the bar.
                turn_word = s.twos.says(merged)
                answer['warnings'] = (self._rules_warning(s) + runes + ([phone_texts.TURN[turn_word]] if turn_word else [])
                                      + (self._pairs_fit(s, merged, frame) or self._pairs_left(s, merged, frame)) + answer['warnings'])
                if s.mode == 'preview':   # work order 172, the switch "no Go" of the app: which of these lines only inform, and what an earlier plan said that nobody has read
                    answer['infos'] = plan_result.infos(answer['warnings'], runes)
                    unread = self._unread(s, answer['plan'], frame, warnings + text + full)
                    answer.update({'unread': unread} if unread else {})
                    s.plan['looks'] = bool(unread or s.plan['first_live'] or self._rules_open(s) or [line for line in answer['warnings'] if line not in answer['infos']])   # it needs the eye of the user (`confirm`)
            except Refusal:
                s.plan = None
                raise
            answer['enemy_icon'] = s.icon_now
        return answer

    def _lower(self, s, frame):
        """True when each enemy HP bar on FRAME, a planning picture, is surely below full."""
        bars = [enemy.active(lower, upper) for _, _, lower, upper in rules.stack(rules.bars(frame, self._arena(s, frame)))]
        return bool(bars) and all(bar != '?' and bar < enemy.FRESH_PCT for bar in bars)

    @staticmethod
    def _rests(s, move, frame, changed):
        """Issue #151: FRAME shows the board at rest after MOVE (CHANGED: it is surely another board than before). Keeps it with the 2消 that counted in that move. Not under the green grid: only the first batch clears there.
        (Issue #179: that board says which types clear in twos all the same.)"""
        value, grid = s.flags.get('--2-match'), move['plan']['call'].get('overlay') == 'grid' or '--overlay' in s.flags
        s.rested = (value, frame) if changed and value and not grid else None
        s.fell = (move['name'], value, grid, frame) if changed else None

    def _pairs_left(self, s, merged, frame):
        """Issue #151 (review 168A, M1): the line of `warnings` when the board at rest after the last move contradicts the 2消 of this plan, or []. When a type clears in twos in the later batches, two of its runes that
        touch cannot stay there. If they do, the team clears twos in the first batch only, and the plan counts combos that do not come. A QUESTION and no judgement: an enemy or a card can turn runes after the move.
        Only a board that nothing has changed since that move, only the types that counted then and count now, and only runes without a mark (a locked, a frozen or a sealed one does not clear)."""
        value, rest = s.rested or (None, None)
        if value is None or '--2-match' not in merged or self._board_moved(rest, frame) is not False:
            return []
        was, now = (set() if kind == 'first' else set(rules.members(colours)) for colours, kind in map(rules.twos, (value, merged['--2-match'])))
        left = twos.pairs(s.plan['plain'], was & now)
        return [phone_texts.pairs_left(options.signs(left))] if left else []

    def _pairs_fit(self, s, merged, frame):
        """Issue #179 (twos_fit.py): the line of `warnings` when the boards after the last moves do not fit the 2消 of this plan (or a plan without one), and another set of types explains them; else []. It is a line for the
        user and changes nothing. The board of this plan is the one at rest after the last move, when nothing has changed it since (`_board_moved`): the solver log has read it, so no picture is read here."""
        fell = s.fell
        moved = self._board_moved(fell[3], frame) if fell else None
        s.fell = fell if moved is None else None   # one time: another path for the same board says nothing new
        if moved is False and len(s.plan['plain']) == 5:
            s.fit.add(fell[1], twos_fit.fits(self._log_text(s, fell[0]), s.plan['plain'], fell[2]))
            cut = turned_runes.cut_short(self._log_text(s, fell[0]), s.plan['plain'], fell[2])   # issue #170
            if cut:
                self._log(s, f'{fell[0]} | route | {cut}')
        said = s.fit.says(merged.get('--2-match'))
        return [phone_texts.pairs_fit(*map(options.signs, said))] if said else []

    def _unread(self, s, plan, frame, lines):
        """Work order 172, for the switch "no Go" of the app. LINES, what the preview plan PLAN says about the last move, come one time, with the first plan after it. The app can lose that answer, and the user can cut
        it with Stop: then nobody has read them, and with the switch his next tap on Plan would play. So the later plans have them in `unread` (never in `warnings`: for each other app nothing changes), until the app
        asks for a ticket of a plan that had them: that is his Go. Another path for the same board (`exclude`) is no answer: the lines are about the enemy and the screen, not about the path. The next GO, the step
        `next`, a read and a new session end them too, and the line STILL_FULL ends when each bar on FRAME, the planning picture, is surely lower (WAS_FULL says that itself: it waits for his Go)."""
        old = s.told[1] if s.told else []
        answered = {phone_texts.STILL_FULL: self._lower(s, frame), phone_texts.OTHER_ENEMY: s.other is None, phone_texts.NO_BAR: rules.known(rules.bars(frame, self._arena(s, frame)))}   # by the picture; the second one also by a wave step or a set of rules
        old = [line for line in old if line not in lines and not answered.get(line)]
        old, s.news = [line for line in old if line not in s.news] + s.news, []   # and what this picture says to such an app alone
        s.told = plan, old + lines
        return old

    def _with_choices(self, s, refusal, frame, merged, reading=None):
        """Work order 138, point 3: REFUSAL of a plan, with what a client can answer. `read_defender` carries the reading of the icon on FRAME (`icon`) and the entries of the defender list that fit
        it (`choices`); `shield_decision` carries the shield rules that the flags permit. Each choice is a `defender` or `flags` that `session/wave` took before this order: no new way in."""
        if refusal.code == 'read_defender':
            reading = reading or defender.read(frame)
            refusal.more.update(icon=self._icon_field(s, reading, merged), choices=rules.defender_choices(reading, self._own(s)))
        elif refusal.code == 'shield_decision':
            # the cells from the words of the tool (`shielded runes at 4,1 5,3 3,4.`): `cells` of a refusal loses a cell that stands before a full stop
            shielded = re.search(r'shielded runes at ((?:[0-5],[0-4][ .])+)', refusal.text)
            refusal.more.update(choices=rules.shield_choices(len(shielded[1].split()) if shielded else 0))
        return refusal

    # ---- work order 166: the user said that the green grid is there (`--overlay=grid`), and a picture does not show it ---------------------
    @staticmethod
    def _grid_hidden(frame, merged):
        """None, or why FRAME does not show the green grid although the user said that it is there: grid_board.look cannot take the grid out of it (no grid on the picture, a grid that fades in or out,
        an effect over the wood). Without the rule of the user always None: the tools look for the grid by themselves."""
        if '--overlay' not in merged:
            return None
        try:
            spin_one.grid_board.look(frame)
        except spin_one.grid_board.Unexplained as error:
            return str(error)
        return None

    @staticmethod
    def _grid_doubt(frame):
        """None, or why another picture of the grid can be better (review 166, M1): the cell reader flags a rune of FRAME that is a saved plain one (spin_one.grid_doubt)."""
        doubt = spin_one.grid_doubt(frame)
        return 'the cell reader flags a plain rune under the grid: ' + ', '.join(f'{x},{y}:{label}' for x, y, label in doubt) if doubt else None

    def _grid_fault(self, frame, merged):
        """None, or (code of wave_look.AGAIN, why): one more picture of the same screen can show the board under the grid better than FRAME."""
        for code, why in (('grid_hidden', self._grid_hidden(frame, merged)), ('grid_doubt', self._grid_doubt(frame))):
            if why:
                return code, why
        return None

    def _grid_first(self, s, shots, merged):
        """(SHOTS with the first one without a fault in front, None), or (SHOTS, the fault of the first one). Auto-wave keeps its order: its first picture is the one that shows every enemy HP bar."""
        fault = self._grid_fault(shots[0].frame, merged)
        if fault and s.mode == 'preview' and not self.unlooked:   # (a move that nobody looks at: as auto-wave)
            for n, shot in enumerate(shots[1:], 1):
                if self._grid_fault(shot.frame, merged) is None:
                    return [shot, *shots[:n], *shots[n + 1:]], None
        return shots, fault

    @staticmethod
    def _may_look(s, body, shots):
        """Once for each plan, and never where the app of today cannot answer `need`: a second one for the same plan (a hidden HP bar, the GO and END marks), and another plan for the same picture."""
        return len(shots) == 1 and not s.looks and body.get('exclude') is None and turn.marks.find_go(shots[0].frame) is None

    def _look_again(self, s, code, why, warnings):
        """The answer `need`: more pictures of the same screen in one request, as for a hidden HP bar. When none is better, the tools judge the first one as before work order 166 (under the grid: an ordinary board, with
        the line GRID_UNSEEN_LINE, or a refusal). WARNINGS: what this picture said about the last move; it goes with the plan."""
        s.looks, s.said = s.looks + 1, s.said + warnings
        self._log(s, f'bridge | plan looks again: {code}: {why}')
        wait, most, phone = wave_look.AGAIN[code]
        return dict(need=dict(frames=most, gap_ms=wait, code=code, phone=phone, why=why), auto=self._auto(s))

    @staticmethod
    def _by_lock(frame):
        """The cells of FRAME beside a locked rune, at a side or at a corner (marks.find_locked: at least three of them on a board). The light of a locked rune moves and sparkles, and it reaches over them.
        Issue #185: a spark can lie over such a rune (1 of 13 recorded pictures of one still board), and then nobody knows it. The next picture is planned as it stands: a mark that stays is refused as before.
        Auto-wave holds each path that comes after such a picture (first_live.py, `lock_spark`).
        Issue #194: between two pictures of one still board such a cell nearly never keeps its pixels: 0 of 672 recorded pairs at a side, 17 of 252 at a corner. Each other cell does: 692 of 692."""
        locked = turn.marks.find_locked(frame)
        return {(x, y) for x, y in board_pane.BOARD if (x, y) not in locked and any(abs(x - a) <= 1 and abs(y - b) <= 1 for a, b in locked)}

    def _grid_go(self, s, p, frame, refusal):
        """A REFUSAL of the live picture of a plan that was made under the grid: it asks for ONE more live picture of the same plan before the plan is closed, when the user said that the grid is there and
        this picture does not show it, or when every cell that it names is a plain rune that the reader flags (`_grid_doubt`). The next picture is judged from zero, with its own ticket."""
        if p['call'].get('overlay') != 'grid' or not p['grid_left'] or p['tries'] >= TRIES:
            return
        hidden = self._grid_hidden(frame, {'--overlay': 'grid'}) if p['grid_said'] and refusal.code in ('board_changed', 'gate_refused') else None
        doubt = {(x, y) for x, y, _ in spin_one.grid_doubt(frame)} if not hidden and refusal.cells else set()
        if hidden or doubt and set(refusal.cells) <= doubt:
            p['grid_left'] -= 1
            refusal.again, refusal.look = 'fresh_frame', 'grid_hidden' if hidden else 'grid_doubt'
            if s.mode == 'auto-wave':   # review 174, F1: an app that does not know these two reasons takes no other picture by itself, so auto ends here and Go is dead
                refusal.why = Why('grid_go_auto', refusal.text) if hidden else Why('grid_doubt_auto', refusal.text)
            else:
                refusal.why = Why('grid_go', refusal.text) if hidden else Why('grid_doubt_go', refusal.text)
            self._log(s, f'{p["name"]} | ' + (f'the live picture does not show the grid ({hidden})' if hidden else self._grid_doubt(frame)) + ': one more live picture of this plan')

    @staticmethod
    def _rune_lines(answer):
        """Work orders 170 and 179: the short lines of `warnings` about the path. First the chances (天降, no promise): in how many of the falls that the PC played the kept types all stay (`火 stays 93%`), and in how many the
        number of combos holds (`<= 4 holds 97%`). Then how many runes of the wished types the path clears (`水火 14/16`). They stand in front of the other lines (`make_plan`), so the bar never cuts a chance for a line
        that is longer."""
        kept, most, wished = answer.get('kept'), answer.get('at_most'), answer.get('preferred')
        return ([f'{options.signs(kept["types"])} stay{"s" if len(kept["types"]) == 1 else ""} {kept["stays"]}%'] if kept else []) + ([f'<= {most["combos"]} holds {most["holds"]}%'] if most else []) + (
            [f'{options.signs(wished["types"])} {wished["cleared"]}/{wished["of"]}'] if wished else [])

    @staticmethod
    def _grid_lines(call, merged):
        """Work order 164: the lines of `warnings` for a wave with the green grid (CALL: drag.execute_plan got the grid of the picture; MERGED: the user said `--overlay=grid`)."""
        seen, said = call.get('overlay') == 'grid', '--overlay' in merged
        return [spin_one.FIRST_BATCH_LINE] * (seen or said) + [spin_one.TWOS_LATER_LINE] * ((seen or said) and rules.twos(merged.get('--2-match', ''))[1] == 'later') + [spin_one.GRID_UNSEEN_LINE] * (said and not seen)

    @staticmethod
    def _ends(s, exclude, merged, frame):
        """The end cells of the earlier plans EXCLUDE (their IDs) of this board: the user wants another plan (preview)."""
        if exclude is None:
            return []
        if not isinstance(exclude, list) or not 1 <= len(exclude) <= 20 or not all(isinstance(p, str) for p in exclude):
            raise BadRequest('exclude: 1 to 20 IDs of plans')
        if s.mode != 'preview':
            raise Refusal('preview_only', 'another plan is a choice of the user: preview only')
        board = drag.board(frame).tobytes()
        if any(s.offered.get(p, (None,))[0] != board for p in exclude):
            raise Refusal('plan_gone', 'exclude: a plan that was not made for this board. Plan without it', 'new_plan')
        if '--end' in merged or set(merged) & set(rules.MECHANIC):
            raise Refusal('no_alternative', 'the rules of this wave fix the end cell or the search: there is no way to ask the solver for another plan')
        return [s.offered[p][1] for p in exclude]

    def _ends_first(self, s, shots, body):
        """Issue #130 (2026-12-25, 23:31:43): auto-wave stopped with `wave_not_same` at the same enemy. A heart of the last move stood in front of ONE END of his full HP bar on the planning picture, so the bar had a
        number and another place there (wave_look.placed) than on the live picture. Now the service asks for more captures of the same screen, once for each plan, as for a hidden bar, and keeps the first one
        (`s.cut`). A better picture is planned in the place of that one. Not beside a judged frame of this wave: `_still` compares with that one, and asks by itself.

        THE PICTURE THAT IS PLANNED IS THE ONE THAT IS COMPARED WITH THE ENEMY OF THIS WAVE (the first form of this look gave a GO on a new enemy with the rule of the old one: gods-night/b m36, played again on
        2026-12-27). So: (1) only the first picture is looked at, and only when it would be planned as it stands (its bar has a number); (2) a better one shows the same enemy with his whole bar (wave_look.completes), and
        it is surely the enemy of the wave before it (`s.met`), when there is one; (3) in every other case the order stays, and the answer is the one of before this issue; (4) the loop of `_before_plan` compares a
        picture that is not the first one too.

        Issue #152, L3: in preview too, for a wave with a rule about the enemy: `_met_another` compares this picture with the one before it and with the next one, a bar at another place is `another enemy` there, and
        the rules of the wave were to check for nothing (4 of the 82 pairs of pictures of the owner). The first capture is not kept there: nothing is played without his look at the path."""
        asked, s.cut, auto = s.cut, None, s.mode == 'auto-wave' or self.unlooked
        if (s.stop or self._rules_open(s) or s.last is not None) if auto else (self.cells or s.met is shots[0].frame or s.rules_sign is not None or not options.enemy(s.flags)):
            return shots
        shots = [*([asked] if asked else []), *shots]
        cut, arena = shots[0], self._arena(s, shots[0].frame)
        if not rules.known(rules.bars(cut.frame, arena)) or wave_look.placed(cut.frame, arena):
            return shots
        if self._may_look(s, body, shots):
            s.cut = cut if auto else None
            raise Refusal('enemy_bar_unreadable', 'something is in front of one end of an enemy HP bar on the planning frame, so its place is not sure', look='bar_hidden')
        better = next((shot for shot in shots[1:] if wave_look.completes(cut.frame, shot.frame, arena)
                       and (s.met is None or wave_look.is_same(wave_look.judge_frames(s.met, shot.frame, arena=arena, moved=False)))), None)
        return shots if better is None else [better, *(shot for shot in shots if shot is not better)]

    def _before_plan(self, s, shots, body):
        """The state of the wave decides first. Returns (warnings for preview, SHOTS): in auto-wave the first capture that shows every enemy HP bar (and the enemy of the last judged frame) comes to the front."""
        out, frame = [], shots[0].frame
        if s.move and (s.mode == 'auto-wave' or s.move['arena'] or self._arena(s, frame)):   # the arena: spin.sh refuses the next move too until a frame after the last one was judged
            raise Refusal('result_missing', 'the last move was sent and no settled frame after it was judged: send result until it is settled, or make a wave step')
        if s.move:   # preview without a result: this frame is the frame after the move
            verdict, _ = wave_change.update(s.folder, frame, before=s.move['frame'])   # a stage (the arena was refused above)
            sub = verdict.sub_wave, verdict.sub_reason   # work order 126: the HP-bar answer is part of the one wave signal of the tools
            before = s.move['bars']
            hidden = not (rules.readable(before) and rules.readable(rules.bars(frame)))   # a bar that the service cannot read, before or after the move
            changed = self._board_moved(s.move['frame'], frame)
            self._rests(s, s.move, frame, changed)
            self._turn_used(s, changed)
            self._exit_line(s, 3, 'no settled frame after the move; the next planning frame was judged')
            s.move, said, s.text = None, s.text, None   # issue #152, L5: a picture of the watch is being read (`_watch_text`). Only its word for the end counts here: `_join_text` took it for a reading of a judged frame (status 400)
            self._doubt(s, 'a move without a result: only the next planning frame was judged')
            s.after = 'no result came, and only this picture was judged'
            if verdict.changed == 'yes':
                s.need_step = Why('wave_step', 'the wave changed: ' + verdict.reason)
            elif sub[0] == 'ended':   # work order 138, point 11: the picture never decides alone after an ended bar
                s.need_step = Why('hp_bar_ended', f'an enemy HP bar ended ({sub[1]}): the same enemy with its next bar, or a new enemy (wave {verdict.changed}: {verdict.reason})')
            elif verdict.changed == 'unsure' or hidden:   # review 138, M1: a frame after a move that does not show the same enemy surely
                s.need_step = Why('wave_unsure', f'the frame after the last move does not show surely that the same enemy stands there (wave {verdict.changed}: {verdict.reason}; HP bar {sub[0]}: {sub[1]})')
            elif sub[0] != 'same':
                out.append(f'wave {verdict.changed}: {verdict.reason}; HP bar {sub[0]}: {sub[1]}')
                s.still_full = self._enemy_code(verdict, (rules.stack(before), rules.stack(rules.bars(frame)))) == 'no_damage'   # the line of `make_plan` for a bar that is still full
            if said is not None and self._over(said.result()):
                s.need_step = Why('battle_over', 'the battle is over')
        if s.need_step and s.need_step.code == 'wave_step':
            raise Refusal('wave_step', f'{s.need_step}. Read the enemy, then make the wave step (its own flags' + (', the name of the defender and a new frame)' if self._arena(s, frame) else ')'))
        # Work order 138, point 11: in preview and in auto-wave, until the user has said `same` or `next`. In the arena the tools ask for the read of the defender after such a frame (a bar that is
        # full again, an upper bar that is gone, a frame that cannot decide): then their question comes, with its choices, and the read step is the wave step that opens both.
        # Review 138, M1: the same fence after every frame after a move on which the service did not read `the same wave` (`wave_unsure`: no battle screen, a bar that it cannot read, a picture
        # between the limits). Only a wave step takes `need_step` away: this refusal never does.
        if s.need_step and not (self._arena(s, frame) and wave_change.unread(s.folder)):
            if s.need_step.code == 'battle_over':
                raise self._ended(s)
            step = 'Look at the game, then make the wave step: `same` for the same enemy, `next` for a new one'
            if s.need_step.code == 'hp_bar_ended':
                raise Refusal('hp_bar_ended', f'{s.need_step}. The pictures cannot tell the two apart. {step}', cells=[])
            raise Refusal('wave_unsure', f'{s.need_step}. {step}', cells=[])
        shots = self._ends_first(s, shots, body)
        frame = shots[0].frame
        self._met_another(s, frame)
        self._another_battle(s, frame)
        if s.mode != 'auto-wave':
            self._other_enemy(s, frame)
            if self.unlooked:
                return out, self._as_auto(s, shots)
            if s.stood is None and rules.known(rules.bars(frame, self._arena(s, frame))):
                s.stood = frame
            return out, shots
        if s.stop:
            raise Refusal('auto_stopped', f'auto-wave has stopped: {s.stop}. Make a wave step to go on', why=s.stop)
        self._rules_check(s)   # work order 154: after a sign, auto-wave plays a wave with rules about the enemy only after the user has said them again
        return out, self._unseen(s, shots, s.last)

    def _unseen(self, s, shots, before):
        """The questions about the enemy on the picture of a plan whose path nobody sees before the move: a turn of auto-wave, and one tap on Plan with the switch "no Go" of the app (`_as_auto`). Each enemy HP bar can
        be read, the enemy is surely the one of BEFORE (a frame of this wave; None: there is none), and no bar is empty while he still stands. Returns SHOTS with the first one in front that answers them all, else
        raises the refusal of auto-wave."""
        first, frame = None, shots[0].frame
        for n, shot in enumerate(shots):
            try:
                now = rules.bars(shot.frame, self._arena(s, shot.frame))
                if not rules.known(now):   # (work order 167: limits are enough, because the answer after the move says when they are not)
                    raise Refusal('enemy_bar_unreadable', 'an enemy HP bar cannot be read on the planning frame: auto-wave does not play what it cannot see end', look='bar_hidden')
                if before is not None:
                    self._still(s, before, shot.frame, now)
                if rules.empty(now):   # work order 138, point 12 (after a wave step there is no frame to compare with: the bar itself says it)
                    raise self._last_hit()
                if shot.frame is not frame:   # the first picture shows no bar that can be read, and THIS one is planned: it is compared with the enemy of this wave too
                    self._met_another(s, shot.frame, keep=False)
                    if s.mode == 'auto-wave':   # (else `rules_now.open` of the answer says it)
                        self._rules_check(s)
                self._other_enemy(s, shot.frame)   # the frame of the plan itself: the first one can have something in front of the bar
                return [shot, *shots[:n], *shots[n + 1:]]
            except Refusal as refusal:
                if not refusal.look:   # another enemy, a bar that ended: no other capture is asked after that
                    raise
                first = first or refusal
        raise first

    @staticmethod
    def _nobody_looks(s, body):
        """The field `nobody_looks` of a `plan` or a `confirm` (PROTOCOL.md, 'The switch "no Go" of the app'): one tap on Plan plans and plays, and nobody sees the path before its move. The principle: such a move is as
        strict as a move of auto-wave. Only in preview (auto-wave asks its questions by itself). A client that does not say it gets the answers of before."""
        said = body.get('nobody_looks', False)
        if not isinstance(said, bool) or said and s.mode != 'preview':
            raise BadRequest('nobody_looks: true or false, and true only in preview')
        return said

    def _as_auto(self, s, shots):
        """The plan of a move that nobody looks at (`_nobody_looks`) goes through the function of auto-wave (`_unseen`), against the newest frame that surely showed the enemy of this wave (`s.stood`). More pictures are asked
        for as there (`need`). But what auto-wave refuses, or why it would have stopped after the last move, is no refusal here: it is a line for `unread`, so the path waits for Go, and the bar of the app says why. (The
        mode of the session does not change for that: a refusal would take the path away, and a stop would stay until a wave step.)"""
        s.news = [line for line in s.news if line == phone_texts.OTHER_ENEMY]   # (that one is of `_other_enemy`, for this picture)
        if s.after:
            s.news.append(f'after the last move: {s.after}')
        try:
            shots = self._unseen(s, shots, s.stood)
            s.stood, s.other = shots[0].frame, s.other if self._unruled(s) else None   # (without a rule and with Enemy read OFF `_other_enemy` has judged that one)
        except Refusal as refusal:
            if refusal.look and len(shots) == 1 and not s.looks:
                raise   # one time: more captures of the same screen (`make_plan`)
            line = {'enemy_bar_unreadable': phone_texts.NO_BAR, 'last_hit': phone_text('last_hit')}.get(refusal.code, phone_texts.OTHER_ENEMY)
            self._log(s, f'bridge | nobody looks at this path, so it waits for Go: {refusal.code}: {refusal.text}')
            if line == phone_texts.OTHER_ENEMY and s.other is None:
                s.other = shots[0].frame   # so another path for the same board does not answer it (`_unread`)
            s.news += [line] * (line not in s.news)
        return shots

    def _met_another(self, s, frame, keep=True):
        """Work order 157: a rule about the enemy never goes into another battle in silence, also when the service did not see the battle end (the last move was played by hand, the overlay was folded:
        the owner stood in another stage with the rules of the battle before, 2026-12-26). When the planning FRAME surely shows another enemy than the newest frame of this wave (the `yes` of the ONE
        rule: other bar places or another picture, and every bar full), that is a sign as each other one: the rules are to check. They are not dropped: it can be the next wave of the same battle.
        So is an HP bar that ended (`sub_wave`; issue #138, L2: a rule is the word about ONE phase, and after a Stop he can have played by hand). On 667 recorded pairs of planning pictures: 288 of 339 changes, 26 of
        27 ended bars (the last one only reads empty, and the enemy stands there), and 5 of 301 pairs of one enemy. An `unsure` says nothing here. Only for a wave with a rule about the enemy: nothing changes for a plain wave. In auto-wave only while there is no judged frame of this wave (after the tap on
        Auto): else `_still` compares with that one, more strictly, and its refusal (`wave_not_same`: the exact reason) is a sign too.

        A FRAME that is `unsure` never takes the place of the enemy: it stands beside him (`s.unclear`), and the next one is compared with BOTH, so no question of before gets lost. Else a new enemy gets a GO with the rule
        of the old one (2026-12-27, made of recorded pictures): something hid the whole bar of the first picture (gods-night/b m36) or its last part, so it had no number (m137), and the clear pictures of the new enemy
        were then compared with that one. KEEP false: FRAME is only compared."""
        arena = self._arena(s, frame)
        now = rules.bars(frame, arena)
        if not options.enemy(s.flags):
            if s.enemy_read and rules.known(now) and wave_look.placed(frame, arena):   # nothing is asked in such a wave, but `_ends_first` must know its enemy (with OFF: `_other_enemy`)
                s.met = frame
            return
        if s.met is not None and s.rules_sign is None and (s.mode != 'auto-wave' or s.last is None):
            verdicts = [wave_look.judge_frames(one, frame, arena=arena, moved=False) for one in (s.met, s.unclear) if one is not None]
            another = next((verdict for verdict in verdicts if verdict.changed == 'yes' or verdict.sub_wave == 'ended' and not self._only_empty(verdict, now)), None)   # (a bar that reads empty with the enemy behind it is no other phase)
            if another:
                self._doubt(s, f'the planning frame shows another enemy than the last frame of this wave: {another.reason}' if another.changed == 'yes' else f'an enemy HP bar ended since the last frame of this wave: {another.sub_reason}')
            elif verdicts[0].before and (verdicts[0].changed == 'unsure' or not rules.known(now)):   # (a bar without a number: nobody could see after it that the bar before it ended)
                s.unclear = frame if keep else s.unclear
                return
        if keep and now:   # without a bar it shows no enemy at all
            s.met, s.unclear = frame, None

    def _another_battle(self, s, frame):
        """Work order 171: 2消 stays for the battle (and 轉化, work order 173), so it must not go into another one in silence when the service did not see the end of this one. The one clean sign is the coin count (twos.Twos.look). Then the
        rules are to check, as after each other sign: auto-wave refuses with `rules_check`, preview says it first, and `session/rules` (the same set, or another) closes it. In the arena there are no coins."""
        why = '' if not s.twos.on or self._arena(s, frame) or not rules.bars(frame) else s.twos.look(frame, s.flags)
        if why:
            s.fell, s.fit = None, twos_fit.Fit()   # (issue #179)
            self._doubt(s, why)

    @staticmethod
    def _board_moved(before, after):
        """True: the board of AFTER, a planning picture of a stage, is another one than the board of BEFORE. False: the same one. None: AFTER shows no enemy HP bar, so it is no battle screen, or there is no board
        on one of the two (a black or a white screen)."""
        if not rules.bars(after):
            return None
        try:
            return bool(drag.changed_cells(drag.board(before), drag.board(after)))
        except drag.GuardRefusal:
            return None

    def _turn_used(self, s, changed):
        """Work order 171: a move went out (a GO, and the app did not say `not_sent`). 2消 or 轉化 for one turn is used up when the board CHANGED (`_board_moved`); else nobody knows if the move was played, and it
        stays: the next plan says so (phone_texts.TURN)."""
        before, s.flags = s.flags, s.twos.played(s.flags, changed)
        if before is not s.flags:
            used = ' and '.join(name[2:] for name, value in before.items() if s.flags.get(name) != value)
            self._log(s, f'bridge | {used} for one turn is used up | wave={s.wave} flags={json.dumps(s.flags)}')

    @staticmethod
    def _unruled(s):
        """Enemy read is OFF and the wave has no rule about the enemy: then no other question holds auto-wave at another enemy (the icon: `_icon_open`; the rules: `_rules_check`)."""
        return not s.enemy_read and not options.enemy(s.flags)

    def _other_enemy(self, s, frame):
        """Work order 162 (review 159, M1): the ONE question of auto-wave in a wave of `_unruled`. The service did not see the battle end (the last move was played by hand, another stage was opened, nobody was
        sure after the last move), nobody made the wave step `next`, and one tap on Auto played in the next battle. With ON the question about the icon comes there, and a rule about the enemy has `rules_check`.

        `s.met` is the newest frame that surely shows the enemy of this wave. FRAME, the planning frame, is compared with it (wave_look.another_enemy). Another enemy: auto-wave refuses this plan. The answer is a wave
        step: `next`, or `same` that NAMES the flags of the wave (the user says that they are for the enemy on that frame), or `session/rules`. A step `same` that names no flags is no answer, and the question
        comes again: the answer of the service that carried it can be lost, and then nobody has read it. Nothing is asked in preview: the user sees the path and taps Go. But a frame of another enemy never takes
        the place of `s.met` there, also not after his Go (`_judge`): so the first plan of auto-wave after it still asks. In the arena the read of the defender holds, more strictly.

        Work order 172: with the switch "no Go" of the app nobody sees the path of a preview plan before its move. So that plan has a line about the other enemy in `unread`, one time for each other enemy (`s.other`).
        `warnings` stays as it is, and nothing is refused. The next pictures are compared with the newest one of that enemy (issue #174); an answer `not clear` still asks."""
        if not self._unruled(s) or frame is s.met or self._arena(s, frame):
            return
        if s.mode == 'auto-wave' and s.last is not None:   # auto-wave is running, and `_still` has just said that this is the enemy of the last judged frame
            s.met = frame if s.met is s.last else s.met
            return
        if not rules.bars(frame):   # no enemy HP bar: the frame says nothing about the enemy
            return
        another, why = wave_look.another_enemy(s.met, frame) if s.met is not None else (False, 'the first frame of this wave')
        if another and s.mode == 'auto-wave':
            s.asked = frame
            raise Refusal('another_enemy', f'the planning frame shows another enemy than the frames of this wave before it: {why}. Another battle or wave: make the wave step `next`. The same enemy: make the wave '
                          'step `same` with the flags of this wave', cells=[])
        if another is False:
            s.met, s.other, s.news = frame, None, []
        elif another and (s.other is None or wave_look.another_enemy(s.other, frame)[0] is not False):
            s.other, s.news = frame, [phone_texts.OTHER_ENEMY]
        elif another:   # issue #174, B-L1: the other enemy that he was told about still stands there. His NEWEST picture stands for him: the first one gets old (his HP, the light round him), and an answer `not clear` asked again
            s.other = frame

    @staticmethod
    def _ended(s):
        """The refusal of every plan after the end of a battle, in both modes, until the wave step `next`, and of a step `same` (`wave`; work order 157)."""
        return Refusal('battle_over', f'{s.need_step}. Make the wave step `next` when the board of the next battle is there: that wave starts with no rule', cells=[])

    def _still(self, s, before, frame, now):
        """auto-wave: the enemy is the one of the frame BEFORE and no bar rose (nothing was played between the two). NOW: the bars of FRAME (rules.bars). Work order 167: with a sign that turns in front of
        the enemy a bar below full that stands where it stood says it (wave_change.by_the_bar); a full bar does not."""
        arena = self._arena(s, frame)
        verdict = wave_look.judge_frames(before, frame, arena=arena, moved=False, near=True)
        if not wave_look.is_same(verdict):
            self._note(s, 'bridge', verdict)
            if self._only_empty(verdict, now):   # work order 138, point 12: the same enemy, and the only thing wrong is that its bar reads empty
                raise self._last_hit()
            raise Refusal('wave_not_same', f'the enemy is not surely the one of the last frame (wave {verdict.changed}: {verdict.reason}; HP bar {verdict.sub_wave}: {verdict.sub_reason})',
                          look=wave_look.again(rules.stack(rules.bars(before, arena)), rules.stack(now), verdict))

    @staticmethod
    def _only_empty(verdict, now):
        """True when VERDICT of two frames says the same wave by the same bars and the same picture, no bar followed another one (no refill, no upper bar gone), and its HP-bar answer `ended` comes
        from a bar of NOW (rules.bars of the later frame) that stands at its place and reads 0. Every other reason of `ended`, a `yes` and an `unsure` are not this case."""
        return verdict.changed == 'no' and verdict.code == 'same' and not verdict.bar_changed and verdict.sub_wave == 'ended' and rules.empty(now)

    @staticmethod
    def _last_hit():
        """Work order 138, point 12 (the first live session of the app, 2026-12-25): a living enemy whose HP bar reads empty. Auto-wave does not play it: a move that kills brings the next enemy, and
        the user decides that turn. Its own code and its own text; before, it was `wave_not_same` at each start of auto-wave."""
        return Refusal('last_hit', 'an enemy HP bar is empty and the enemy still stands (a rest of HP below one percent): auto-wave does not give the last hit. Plan in preview and tap Go', cells=[])

    def _note(self, s, name, verdict):
        """Review 130: the same digits of the two counts say nothing about another enemy picture. The log keeps them beside such an answer, so that the two frames can be looked at afterwards."""
        if verdict.note:
            self._log(s, f'{name} | a reading that decides nothing: `{verdict.note}`: the digits of the chest and coin count are the same, and the rule says: wave {verdict.changed}: {verdict.reason}')

    def _icon_rule(self, s, reading, merged):
        """The rule of the icon READING as this app gets it beside the rules MERGED of its wave: under a name that its panel has, and that it can add (rules.offer)."""
        return rules.icon_flags(reading, self._as_client(s, merged), self._own(s))

    def _icon_open(self, s, reading, merged):
        """rules.icon_question for this session: (code, text) of what the service must still hear about the enemy icon READING with the rules MERGED, or (None, '') when nothing is open.

        Work order 159 (issue #141): the ONE place of the switch Enemy read (`enemy_read` of the session start). OFF: the owner reads the enemy and sets the rules himself, so the icon is never a
        reason to refuse or to ask, also an icon with a rule and an icon for which the tools always stop. What the PC read stays in the answers (`icon`, `enemy_icon`). One question is as with ON: a
        read step was recorded and it NAMED an entry of the defender list. That name is the word of the user about a rule, and the wave must hold it (`unlisted` names nothing; the app names no
        entry). No other refusal, stop or sign looks at the switch."""
        name = s.defender if s.read else None
        if not s.enemy_read and rules.entry_of(name) is None:
            return None, ''
        return rules.icon_question(reading, merged, s.icon, name, self._icon_rule(s, reading, merged))

    def _icon_field(self, s, reading, merged):
        """Work order 138, point 2: the field `icon` of an answer: how the service reads the skill icon beside the enemy (`label`, the `flags` that it asks for, `stop`: a kind for which the tools
        always stop), and what the service must still hear about it with the rules MERGED (`code` and its words for the phone; both null when nothing is open: `_icon_open`)."""
        code, _ = self._icon_open(s, reading, merged)
        return dict(label=reading.label, flags=self._icon_rule(s, reading, merged), stop=reading.stop, code=code, phone=phone_text(code) if code else None)

    def _icon(self, s, reading, merged):
        """The skill icon beside the enemy (READING of defender.py) against the flags: (warnings for preview, the field `icon`). auto-wave refuses what the flags do not cover; preview says it.

        Work order 138, point 1: after `defender: unlisted` the service keeps its own reading (before, any name opened every icon). Point 6: the refusal keeps the code `enemy_rule` and the
        sentence that the app of work order 132 reads; which of the three questions is open is `icon.code`, and its words are `refused.phone`. The rule is rules.icon_question (`_icon_open`)."""
        s.icon_now = reading.label
        code, text = self._icon_open(s, reading, merged)
        field = self._icon_field(s, reading, merged)
        if code is None:
            return [], field
        if s.mode == 'auto-wave':
            raise Refusal('enemy_rule', text, cells=[], why=Why(code, text), more=dict(icon=field))
        self._doubt(s, f'the service asks about the icon `{reading.label}`', sign=False)   # a word for another label, or for other rules. (Work order 154: a question, as `enemy_rule` in auto-wave: no sign for the rules)
        return [re.sub(r', or say icon_read "[^"]*" in a wave step$', '', text)], field

    def _run_plan(self, s, name, options, search, ran, merged, own, shots, received, icon=None, until=None):
        pool, kept, refused = self.seam.pool, {}, None
        pool.take_calls()
        began = checked = time.perf_counter()
        real, had, asked, stopped = pool.run, 'run' in vars(pool), [], []

        def icon_first(cmd, *args, **kw):
            """Work order 138, point 4: auto-wave judges the enemy icon when the tools start their first search, and not after it. Everything that the tools refuse before a search (a read of
            the defender, a shield decision, a glow that nobody named, more frames) comes first, as before; a wave whose icon is open gets its refusal without the search (3 to 8 s) for a path
            that nobody gets. When a reading of the cells of this frame has refused the board (`ABORT=`: an unknown or a special rune, the outline of a shape), the search is left alone: it
            ends by itself at its own reading of the board, or the tools gave it the cells as options, and the icon is judged after it, as before this order."""
            reading = '--inspect-cells' in map(str, cmd[2:])   # a reading or a search, as nodepool.Pool.run tells the two apart
            if not reading and not asked and not stopped:
                try:
                    asked.append(self._icon(s, icon.result(), merged))
                except Refusal as refusal:
                    raise _IconFirst(refusal) from None
            done = real(cmd, *args, **kw)
            out = done.stdout if reading else b''
            if b'ABORT=' in (out.encode('utf-8', 'replace') if isinstance(out, str) else out or b''):
                stopped.append(True)
            return done
        if icon is not None and s.mode == 'auto-wave':
            pool.run = icon_first

        def on_plan(call):
            """In the place of drag.execute_plan: keep the call for the confirm and run the gate on the planning frame now, so a refusal comes with the plan."""
            nonlocal checked, refused
            # work order 138, point 8: the declared sticky cells of this move go with the call, as the outline decision does: spin_one.run forgets both when it ends, and a confirm that judges the
            # planning frame again (a changed answer file) must know them
            declared = seam.special_cells.STICKY_DECLARED
            # work order 161: the runes that the owner set go with the call in the same way (seam.execute)
            checked, call = time.perf_counter(), dict(call, outline=seam.special_cells.OUTLINE_IGNORED, sticky=dict(declared) if declared else None, owner_cells=dict(self.cells) or None)
            early = s.folder / 'early'
            early.mkdir(exist_ok=True)
            verdict, text = self.seam.execute(call, None, self.clock.monotonic(), time.time_ns(), run=early)
            self._stage('gate', checked)
            if verdict == 'go':
                kept.update(call, kept=self.seam.kept)
                # The check of a live frame, on the planning frame itself: with a GO here, a live frame with the same pixels gets this answer (`_gate`).
                again = time.perf_counter()
                kept['passed'] = self.seam.execute(kept, shots[0].raw, self.clock.monotonic(), time.time_ns(), run=early)[0] == 'go'
                self._stage('gate_ahead', again)
            else:
                refused = named(text)
            return 1   # nothing was touched: spin_one takes back its mark that a touch is open (arena)

        try:
            code, printed = self.seam.plan(s.folder, name, options + search, [shot.raw for shot in shots], on_plan, owner_cells=self.cells, until=until)
        except seam.FramesNeeded:
            return dict(need=dict(frames=5, gap_ms=int(turn.MORE_GAP_S * 1000), why='GO and END marks: the tools read them over several captures of the same board'), auto=self._auto(s))
        except _IconFirst as first:
            raise first.refusal from None
        except (turn.Stop, subprocess.SubprocessError, OSError, ValueError) as error:
            raise named(str(error) or type(error).__name__) from error
        finally:
            if had:
                pool.run = real
            else:
                vars(pool).pop('run', None)
            log = s.folder / f'{name}.log'
            self.solved = pool.played(log.read_bytes() if log.is_file() else b'')   # work order 166 (review 164, L4): of the search whose plan is played, not of the last one of a climb
            found = [(a, b) for what, a, b, _ in pool.take_calls() if what == 'solve']   # (it empties the list of the searches: `played` stands before it, the readers of `_look` after it)
            self._look(s, shots[0].frame)
            if found:   # read: every reading and picture test before the search; solve: every search (a climb has several); check: every cell of the plan against the frame after them
                first, last = found[0][0], found[-1][1]
                self.searched = dict(speed=s.speed, ran=ran, **self._cut(self._log_text(s, name), search, last - first, max(b - a for a, b in found)), **({'searches': len(found)} if len(found) > 1 else {}))
                self.stages.update(read=first - began, solve=last - first, check=max(0.0, checked - last))
            else:
                self.stages['read'] = time.perf_counter() - began
        text = self._log_text(s, name)
        if kept or refused:   # (a path came: what it clears is judged first)
            self._clears(text, merged)
            self._not_first(text, merged)
        if refused:
            raise refused
        if not kept:
            stop = re.search(r'^\[TOS\] ((?:ABORT=|NOT_FOUND|ERROR=|.*(?:MISS|INFEASIBLE)).*)$', text, re.M)
            raise named(stop[1] if stop else (printed.strip().splitlines() or [f'the solver ended with code {code}'])[-1])
        if s.played == (self._rows(text), tuple(kept['path'])):
            raise Refusal('same_move', 'the same route on the same board as the last move that was sent: never send a move again. Look at the phone, then make a wave step')
        return self._planned(s, name, text, kept, search, merged, own, shots, received)

    @staticmethod
    def _clears(text, merged):
        """Work order 177: a wave with types that are not in the first batch, and a path of the solver log TEXT that clears NOTHING. No rune of these types is in its first batch, because it has no first batch: for
        the solver that holds the rule (a tool of the PC asks for such a move when no damage is possible). Here it is a turn for nothing, and auto-wave would play it. So it is no plan, as beside `--keep` (work
        order 170). The words say why when the runes of the board prove it: no other type has enough of them for one combo."""
        asked = rules.typed(merged)
        if '--first-wave-no' not in asked or not re.search(r'^\[TOS\] SOLVE .*\bcombos=0\b', text, re.M):
            return
        blocked, two = (''.join(rules.members(asked[name])) if name in asked else '' for name in ('--first-wave-no', '--2-match'))
        proven = not plan_replay.turns(text) and plan_replay.left_to_clear(text, blocked, two, asked.get('--2-match-when', 'all')) == {}   # (a turned rune makes more of a type, so the runes of now prove nothing then)
        raise Refusal('no_plan', 'ABORT=first-wave-no' + ('-too-few no type has runes enough for a combo of the first batch, so the path clears nothing' if proven else ' the path clears nothing') + ' (no touch sent)', cells=[])

    @staticmethod
    def _not_first(text, merged):
        """Issue #191 (review 177, L7): a second count, by code that is not the solver (plan_replay), for a wave with types that are not in the first batch: no rune of them clears there in the path of the solver log
        TEXT. The tools count the types that never clear in this way (spin_one.py), and until now the solver alone held this rule. A board with a rune that this count does not know: the solver alone, as before."""
        types = set(rules.members(rules.typed(merged).get('--first-wave-no', '')))
        if types == {''} or plan_replay.played(text) is None:
            return
        problem, groups = plan_replay.first_batch(text)
        lost = types & {letter for letter, _ in groups or ()}
        if problem or lost:
            raise Refusal('not_first_count', 'not_first_count: ' + (problem or f'the first batch clears {",".join(sorted(lost))}, and the wave has --first-wave-no'), cells=[])

    def _look(self, s, frame):
        """Work order 161: what the tools read of the planning FRAME in this plan (also when it was refused), for `_with_reading`."""
        began = time.perf_counter()
        try:
            self.look = board_pane.look(self.seam.notes, frame, self.cells)
        except Exception as error:   # never a reason to refuse a plan
            self.look = None
            self._log(s, f'bridge | no reading for the board pane: {type(error).__name__}: {error}')
        self._stage('reading', began)

    @staticmethod
    def _log_text(s, name):
        log = s.folder / f'{name}.log'
        return log.read_text(encoding='utf-8-sig', errors='replace') if log.is_file() else ''

    @staticmethod
    def _time_ended(text):
        """The solver log TEXT says that its time ended a search."""
        return bool(re.search('stopped_by=time|time cap used', text))

    @staticmethod
    def _looked_at_all(text):
        """Issue #155, L2: the search for L, T or + shapes of the solver log TEXT ended by itself, before its budget and its time. The search with more of both is the same search, and the user waits for it again."""
        return bool(re.search(r'^\[TOS\] (?:L|SHAPE)_GROUPS_WORK .* finished=all_rungs', text, re.M))

    @staticmethod
    def _cut(text, search, seconds, longest=None):
        """Was the search ended by its time? By the words of the solver log, or because the whole call took as long as its budget (the combo policy does not say when a step that met its target was
        cut: a `false` is what the log can show, not a proof). SECONDS: all searches of the plan together. LONGEST: the longest one of a climb, because the budget is the one of a single search (review 166, L4)."""
        limit = next((int(o.partition('=')[2]) for o in search if o.startswith('--search-ms=')), 8000)   # DEFAULT_SEARCH_MS of autospin.js
        return dict(limit_ms=limit, ms=round(seconds * 1000), cut_by_time=Bridge._time_ended(text) or 0 < limit <= (seconds if longest is None else longest) * 1000)

    @staticmethod
    def _rows(text, marked=True):
        """The board of a solver log as five texts of six letters. MARKED False: a rune with a mark is `?` too."""
        letters = {v: k for k, v in NAME.items()}
        return tuple(''.join(letters.get(re.sub(r'\W+$', '', c) if marked else c, '?') for c in row.split(',')) for _, row in re.findall(r'^\[TOS\] BOARD_ROW(\d)=(.*)$', text, re.M))

    def _planned(self, s, name, text, call, search, merged, own, shots, received):
        facts, frame = replay_session.plan_facts(text), shots[0].frame
        solve = facts['solve']
        s.plan = dict(id=secrets.token_hex(8), name=name, call=call, frame=frame, kind=shots[0].kind, stamp=max(shot.stamp for shot in shots), received=received, rows=self._rows(text), plain=self._rows(text, marked=False), path=tuple(call['path']), touch=self._touch(call), arena=self._arena(s, frame), limit_ms=self._move_limit(s, merged), ticket=None, tries=0, held=None, moves=len(call['path']) - 1, cells=self.cells,
                      asked=tuple(self.solved or ()),   # the options that the solver got (work order 179: `_demands_after`)
                      grid_left=1, grid_said='--overlay' in merged, unlooked=self.unlooked, looks=False, live=False, unclear=False)   # work order 166: under the green grid the plan stays open for one more live picture (`_grid_go`)
        # Work order 127 round 2 (review 127, Medium 2): a plan that rests on a kind of board that no live wave has proven (first_live.HELD) says so, and auto-wave stops for this turn: the
        # confirm of an auto-wave session with a stop is refused (`auto_stopped`), so no GO goes out for it. In preview the user sees the path and taps Go himself.
        held = s.plan['first_live'] = first_live.kinds(dict(call, spark=self.spark), self.solved or (), text)
        if held:
            self._log(s, f'{name} | first_live_kind: {first_live.label(held)} | ' + ('auto-wave holds this turn' if s.mode == 'auto-wave' else 'preview: the user decides'))
            if s.mode == 'auto-wave':
                s.stop = s.stop or Why('first_live_kind', first_live.reason(held))
                if s.stop.code == 'first_live_kind':
                    s.stop.phone = s.stop.words = phone_texts.not_yet(held)   # (None: the text of the code)
        return dict(
            plan=s.plan['id'], wave=s.wave, board=list(s.plan['rows']), rules=self._sources(s, search, merged, own),
            path=[f'{x},{y}' for x, y in call['path']],
            touch=s.plan['touch'],
            first_batch=dict(combos=int(solve.get('first', 0)), cells=[f'{x},{y}' for x, y in facts['cleared'] or []]), combos=int(solve.get('combos', 0)), moves=len(call['path']) - 1,
            results={**facts['results'], **({'CLEAR_ALL': facts['clear_all']} if facts['clear_all'] else {})},
            **({'kept': dict(zip(('types', 'stays', 'falls'), stays, strict=True))} if (stays := plan_replay.stays(text)) else {}),   # work order 170: the kept rune types against what falls in
            **({'preferred': dict(zip(('types', 'cleared', 'of', 'first_batch'), wished, strict=True))} if (wished := plan_replay.wished(text)) else {}),   # and how many of the wished ones clear
            **({'at_most': dict(zip(('combos', 'holds', 'falls'), most, strict=True))} if (most := plan_replay.holds(text)) else {}),   # work order 179: the number of combos against what falls in
            **plan_result.field(text, call.get('overlay') == 'grid' or '--overlay' in merged, lambda why: self._log(s, f'{name} | {why}')),   # work order 172: the groups by batch and rune type, for the line of the app
            enemy_hp=rules.hp_text(rules.bars(frame, s.plan['arena'])), **({'first_live_kind': first_live.label(held)} if held else {}), auto=self._auto(s))

    @staticmethod
    def _move_limit(s, merged):
        """The longest DOWN to UP that the game does not cut (route_limit.limit_ms: the move time less 150 ms), as drag.py judges it before a tap."""
        options = [f'{k}={v}' for k, v in merged.items()] + ([f'--team={s.team}'] if s.team else [])
        return route_limit.limit_ms(spin_one.move_time_of(spin_one.apply_team(options)[0]))

    @staticmethod
    def _touch(call):
        """The finished event list [ms after DOWN, d | m | u, x, y] (None and None for u: the UP has no place), made by the code that drag.send_once uses for its packets."""
        profile = touch_profile.named(seam.PROFILE)
        events = [list(e) for e in touch_profile.timeline(drag.checked_points(call['path'], call.get('animated', ()), profile), profile)]
        return dict(profile=profile.name, ms=events[-1][0], events=events)

    def _sources(self, s, search, merged, own):
        """Every option that the solver got for the plan that is played, and where it came from."""
        team = team_profile.solver_flags(team_profile.for_tools(s.team, False)) if s.team else {}
        own, merged = rules.demands(own), rules.demands(merged)   # (work order 168: the options as the solver has them; work order 170: a kept colour is `--first-wave-no` for it under the green grid)
        out = []
        for option in self.solved or []:
            key, _, value = option.partition('=')
            if key in ('--spin-frame', '--dry', '--raw-board-log', '--worth-rungs'):   # (work order 170: the last one says which part of a search a step of the climb is)
                continue
            floor = key == '--first-combos' and value != own.get(key, merged.get(key))   # work order 166: a floor that nobody typed (the user said another one, `max`, or none)
            source = (self._floor_source(value, merged) if floor else
                      'the user, this turn' if key in own else 'the user, this wave' if key in merged else f'team profile {s.team}' if key.lstrip('-') in team else
                      f'speed {s.speed}' if option in search else 'default of spin.sh' if key == '--combo-policy' else 'move time and touch profile' if key == '--max-moves' else 'read from the frame')
            out.append(dict(rule=key, value=value, source=source))
        return out

    @staticmethod
    def _floor_source(value, merged):
        """Where a floor of first-batch combos comes from that nobody typed (work order 166): under the green grid the number for the whole move counts for the first batch, or the tools climbed."""
        return 'the user: the number for the whole move counts for the first batch' if value == merged.get('--total-combos') else 'the tools: the most combos of the first batch that they found'

    # ---- the gate before the touch ---------------------------------------------------------------------------------------------------
    def _plan_of(self, s, body):
        p = s.plan
        if p is None or not isinstance(body.get('plan'), str) or not secrets.compare_digest(body['plan'].encode(), p['id'].encode()):
            raise Refusal('plan_gone', 'this plan is not open any more (used, refused, or replaced by a newer one). Plan again', 'new_plan')
        return p

    def ticket(self, s, body, _frames, _received):
        """The start of a confirm. The live frame must be captured AFTER this answer: its age is then never more than the time since the ticket, on the clock of the service."""
        p = self._plan_of(s, body)
        if s.told and s.told[0] == p['id']:   # work order 172: the user has tapped Go for this plan
            s.told = None
        s.after = None   # he taps Go for a path that he sees. (A move that nobody looks at has no ticket while this is a reason to look)
        self.clock.sleep(max(0.0, p['received'] + SETTLE_S - self.clock.monotonic()))   # the settle time of spin_one between the two captures
        p['ticket'] = (secrets.token_hex(8), self.clock.monotonic())
        return dict(ticket=p['ticket'][0])

    def confirm(self, s, body, frames, _received):
        p = self._plan_of(s, body)
        ticket, p['ticket'] = p['ticket'], None
        held, p['held'] = p['held'], None
        if s.mode == 'auto-wave' and s.stop:
            if not held:
                raise Refusal('auto_stopped', f'auto-wave has stopped: {s.stop}', why=s.stop)
            s.stop = None   # work order 130: the last live frame of THIS plan did not show the enemy clearly, or it came too late, and the service asked for this one. Whatever is wrong with it stops auto-wave again
        if s.mode == 'auto-wave':
            self._rules_check(s)   # work order 154: no GO in auto-wave either (a sign without a stop: a request of another call that was not valid)
        self.unlooked = self._nobody_looks(s, body)
        if self.unlooked and (not p['unlooked'] or p['looks'] or p['live'] and not held or self._rules_open(s)):   # as `auto_stopped` above: the plan was not asked for such a move, its answer needs the eye of the user, or the service has not asked for one more live frame
            raise Refusal('look_first', 'nobody looked at this path, and it needs the eye of the user before its move. No touch.', cells=[])
        if self.unlooked:
            p['live'] = True
        else:
            self._not_seen_again(s)   # his Go comes in the place of the live frame that the service asked for
        if ticket is None or not isinstance(body.get('ticket'), str) or not secrets.compare_digest(body['ticket'].encode(), ticket[0].encode()):
            raise Refusal('ticket', 'no open ticket for this frame: ask for a ticket, then capture', 'fresh_frame')
        age = body.get('captured_ms_ago')
        if type(age) not in (int, float) or not 0 <= age < 1e9:
            raise BadRequest('captured_ms_ago: the age of the picture in milliseconds, from the time stamp of the picture itself')
        if len(frames) != 1:
            raise BadRequest('frames: one live frame')
        p['tries'] += 1
        try:
            self._device(body)
            if age > (self.clock.monotonic() - ticket[1]) * 1000 + 50:
                raise Refusal('capture_too_old', f'The frame is older than its ticket ({age:.0f} ms by the phone). Capture after the ticket. No touch.', 'fresh_frame')
            return self._gate(s, p, ticket[1], self._decode(s, frames[0]))
        except Refusal as refusal:
            asked = s.mode == 'auto-wave' and bool(refusal.look)   # the service asks for another capture, and the app takes it by itself (`again` beside the refusal)
            if refusal.again == 'fresh_frame' and (p['tries'] < TRIES or self.unlooked):
                p['held'] = refusal.look if p['tries'] < TRIES else None
                if self.unlooked:   # the service looks again as in auto-wave, with the same limits. After the last look only his Go plays this path, and all the looks count as ONE of its live frames
                    p['unclear'] = p['unclear'] or refusal.look in ('bar_hidden', 'picture_moves')
                    if not p['held']:
                        p['tries'] = 1
                        self._not_seen_again(s)   # also when the last live frame was only too late
                if refusal.code == 'capture_too_old' and not asked:   # review 137: `Capturing again.` is not true here. Preview: the plan waits for another Go. Auto-wave: it has stopped
                    refusal.why = Why('too_old_auto', refusal.text) if s.mode == 'auto-wave' else Why('too_old_go', refusal.text)
                raise
            s.plan = None
            self._log(s, f'{p["name"]} | guarded spin exit 1 | do not retry automatically')
            if refusal.again == 'fresh_frame':
                refusal.again = 'new_plan'
                if refusal.code == 'capture_too_old':   # the last live frame of this plan: nothing captures again
                    refusal.why = Why('too_old_auto', refusal.text) if s.mode == 'auto-wave' else Why('too_old_plan', refusal.text)
            raise

    def _gate(self, s, p, since, shot):
        raw, frame, kind, _, stamp = shot
        self._planable(shot)
        if (s.mode == 'auto-wave' or self.unlooked) and p['cells']:   # work order 161: no way leads here (auto-wave refuses the plan, and a wave step makes it void). If one ever does: no GO
            raise Refusal('preview_only', 'a plan with runes that the owner set is played in preview only. No touch.', cells=[])
        if (kind in NATIVE) != (p['kind'] in NATIVE):   # the phone and the PC make a native picture smaller in different ways
            raise Refusal('bad_frame', f'The live frame is {kind}, the planning frame was {p["kind"]}: use one size. No touch.', 'fresh_frame')
        if (stamp - p['stamp']) / 1e9 < since - p['received'] - CLOCKS_S:
            # The planning frame was captured before its request came, a live frame after the ticket: between the two captures the clock of the phone must count at least what the clock of the service
            # counted between that request and the ticket. An old picture with its true time stamp fails here, whatever `captured_ms_ago` says.
            raise Refusal('capture_too_old', 'The time stamps say that the frame was captured before its ticket. Capture after the ticket. No touch.', 'fresh_frame')
        began = time.perf_counter()
        now = rules.bars(frame, p['arena'])
        if s.mode == 'auto-wave' or self.unlooked:
            try:
                self._still(s, p['frame'], frame, now)
            except Refusal as refusal:
                refusal.again = 'fresh_frame' if refusal.look else refusal.again
                if self.unlooked and refusal.code == 'wave_not_same':   # its words for a user who taps the keys himself
                    refusal.why = Why(refusal.code, refusal.text)
                    refusal.why.words = phone_texts.SAME_GO if refusal.look else phone_texts.SAME_PLAN
                raise
            began = self._stage('rules', began)
        # Same pixels, same verdict: a frame with a label has a time stamp, and `_arrive` has seen that this one is newer.
        same = p['call']['passed'] and gate_area.same(p['frame'], frame)
        stamp = time.time_ns()
        try:
            verdict, value = self.seam.execute(p['call'], raw, since, stamp, same=same)
        finally:
            self._stage('gate', began)
            self.stages['node_reads'] = sum(b - a for _, a, b, _ in self.seam.pool.take_calls())
        gate = s.folder / f'drag-gate-{stamp}.raw'
        way = self._way(since)
        if verdict != 'go':
            if not gate.is_file():
                gate.write_bytes(raw)
            refusal = named(value)
            if refusal.code == 'capture_too_old':   # the checks ended more than 3.0 s after the ticket (a busy PC, a slow network): this says nothing about the game
                refusal.look = 'too_old'           # work order 147: in preview too. There it changes no state: it is only the wish `again` in the answer
                self._log(s, f'{gate.name} | too old: {way}')
            else:
                self._grid_go(s, p, frame, refusal)   # work order 166
            raise refusal
        s.plan = s.told = None
        s.move = dict(id=p['id'], name=p['name'], frame=frame, bars=now, gate=gate, rows=p['rows'], path=p['path'], at=self.clock.monotonic(), seen=None, seen_stamp=None, looks=0, plan=p, arena=p['arena'],
                      unread=None, reading=None, gone=False, dark=None, prior=None)   # work order 157 and issue #152: `_watch_text`; the last picture before the one that is judged (`_judge`)
        if p['arena']:   # spin_one: until a frame after it is judged, the next arena move is refused
            wave_change.mark_touch(s.folder)
        if p['cells']:
            self._learn(s, p)
        left = int(drag.MAX_CAPTURE_AGE * 1000 - value * 1000)
        self._log(s, f'{gate.name} | GO given to the app, {value:.3f} s after the ticket; the app touches within {left} ms or not at all ({way})')
        return dict(go=True, plan=p['id'], same_pixels=self.seam.reused, path=[f'{x},{y}' for x, y in p['path']], touch=p['touch'], touch_within_ms=left, age_ms=round(value * 1000), auto=self._auto(s))

    # ---- after the move --------------------------------------------------------------------------------------------------------------
    def _exit_line(self, s, code, why):
        self._log(s, f'{s.move["gate"].name} | exit={code} | {why}')
        self._log(s, f'{s.move["name"]} | guarded spin exit {code} | do not retry automatically')

    def result(self, s, body, frames, received):
        m = s.move
        if m is None or body.get('plan') != m['id']:
            self._doubt(s, 'a result for a move that is not open: the client does not know how its last move was judged')   # (work order 138: `plan_gone` keeps the word in every other call)
            raise Refusal('plan_gone', 'no open move with this plan', 'new_plan')
        touch = body.get('touch')
        if touch not in ('sent', 'not_sent', 'uncertain'):
            raise BadRequest('touch: sent, not_sent or uncertain')
        if touch == 'not_sent':   # nothing was played: the board is the one of the plan
            self._exit_line(s, 1, 'Refused before touch. The app did not touch.')
            if m['arena']:
                wave_change.clear_touch(s.folder)
            s.move = None
            if s.mode == 'auto-wave':
                s.stop = s.stop or Why('not_played', 'the app did not execute the last path')
            return dict(wave='same', sub_wave='same', settled=True, board_changed=False, why=['nothing was played'], auto=self._auto(s))
        if len(frames) != 1:
            raise BadRequest('frames: one frame after the move')
        took = body.get('down_to_up_ms')
        if took is not None and (type(took) not in (int, float) or not 0 <= took < 1e6):
            raise BadRequest('down_to_up_ms: the measured time from DOWN to UP')
        m['took'] = took
        s.played, s.kept, s.offered = (m['rows'], m['path']), {}, {}
        shot = self._decode(s, frames[0], after=True)
        return self._judge(s, m, touch, shot, received)

    def _judge(self, s, m, touch, shot, received):
        """The pictures decide first (HP bars, enemy, board: 50 ms). The text reading of the screen (team HP, dialog, result: seconds) runs beside the next plan when the pictures say
        `same`; the next plan waits for it and refuses when it says stop. In every other case the reading comes first."""
        began, raw, frame = time.perf_counter(), shot.raw, shot.frame
        m['gate'].with_suffix('.post.raw').write_bytes(raw)
        board, moving = drag.board(frame), turn.arena_unsettled(frame)
        try:
            same = not moving and m['seen'] is not None and not drag.changed_cells(m['seen'][1], board)
            changed = bool(drag.changed_cells(drag.board(m['frame']), board))
        except drag.GuardRefusal:   # a flat board region: a black or white screen
            same, changed = False, None
        if not same:
            m['seen'], m['seen_stamp'], m['prior'], m['still'] = None if moving else (received, board), shot.stamp, m.get('still'), frame
        settled = same and received - m['seen'][0] >= STABLE_S and (None in (shot.stamp, m['seen_stamp']) or (shot.stamp - m['seen_stamp']) / 1e9 >= STABLE_S)   # by the arrivals AND by the captures
        since = self.clock.monotonic() - m['at']
        data = None
        if not settled:
            data = self._watch_text(s, m, frame, since)
            if data is None and since <= GIVE_UP_S:
                self._stage('judge', began)
                wish = self._again('board_moves')
                return self._not_yet(s, 'the screen has not settled', dict(wish, phone=phone_texts.NO_BOARD) if self._bare(frame) and not rules.bars(frame) else wish)   # (issue #152, L4: a board that is dark at rest below living enemies is a board)
        arena = m['arena'] = m['arena'] or self._arena(s, frame)
        near = settled and since <= GIVE_UP_S   # work order 167: only this one move lies between the two frames. A result that comes later can show what the user played by hand after it
        verdict, seen = wave_look.judge_frames(m['frame'], frame, arena=arena, near=near, earlier=m['plan'].get('frame')), rules.bars(frame, arena)   # work order 126: one signal, one reading of every HP bar
        bars = verdict.before, rules.stack(seen)
        rests = not verdict.by_bar or wave_look.bar_rests(m['still'], verdict)
        if not rests:   # the bar still falls, or (None) it was hidden on the capture before: the next capture is compared with this one
            m['seen'], m['seen_stamp'], m['still'] = (received, board), shot.stamp, frame
            self._stage('judge', began)
            return self._not_yet(s, 'an enemy HP bar was hidden on the frame before' if rests is None else 'an enemy HP bar still moves',
                                 dict(self._again('board_moves'), phone=wave_look.AGAIN['bar_hidden'][2] if rests is None else phone_texts.BAR_MOVES))
        look = wave_look.again(*bars, verdict) if settled and changed and since <= GIVE_UP_S else None
        if look and m['looks'] < wave_look.AGAIN[look][1]:   # work order 130: the board is still, the enemy is not clear: the next capture is judged from zero
            m['looks'] += 1
            self._log(s, f'{m["name"]} | looks again ({m["looks"]}): {look}: {verdict.reason}; HP bar {verdict.sub_wave}: {verdict.sub_reason}')
            self._stage('judge', began)
            return self._not_yet(s, f'the enemy is not clear: {verdict.reason}', self._again(look, m['looks'], wave_look.AGAIN[look][1]))
        self._note(s, m['name'], verdict)
        wave, why_wave = {'no': 'same', 'yes': 'changed', 'unsure': 'unknown'}[verdict.changed], verdict.reason
        sub, why_sub = verdict.sub_wave, verdict.sub_reason
        if wave == 'same' and sub == 'ended':
            # Work order 138, point 11 (the first live session of the app, 2026-12-25): a bar ended, and the rule says `the same wave` from the same bar places and the same picture. A small enemy
            # changes a share of the picture below the limit of the rule: the NEXT enemy of the stage stood there with a full bar, and the answer was `same`, `a second bar of the same enemy`.
            # After an ended bar the picture never decides alone: the service does not know, and the user says it with a wave step (`need_step` below). No reading can make `same` of this.
            # (review 138, L5: `why` does not repeat the reading of the rule that was wrong on the phone; it stays in the STATUS line of actions.log)
            wave, why_wave = 'unknown', f'an enemy HP bar ended ({why_sub}): the same enemy with its next bar, or a new enemy. The pictures cannot tell the two apart'
        elif wave == 'same' and sub != 'same' and not all(map(wave_change.readable, bars)):   # (work order 167: `same` with a bar without a number comes from its limits)
            # Review 138, M1: with a bar that cannot be read before or after the move the service cannot see a bar end, so the same picture would decide alone here too. In a stage the rule
            # says `the same wave` from the bar places and the picture (in the arena it says `unsure`). The answer is `unknown`, and the user says which enemy stands there.
            wave, why_wave = 'unknown', f'{why_sub}: the service cannot see if a bar ended. The same enemy, or a new one'
        full = verdict.changed == 'no' and sub == 'unknown' and not verdict.proof and self._enemy_code(verdict, bars) == 'no_damage'   # (work order 167: another bar that fell proves the same enemy)
        if full:   # review 138 round 2 (R2-M1): the words of the tools name no new enemy. `why` goes to the log and to the bar of a rest
            why_sub += ', or a NEW enemy with a full bar (a kill in one move looks the same)'
        # Issue #173 (review 174, F8): a shield for shapes that holds makes the damage 1, and so does one that counts runes, groups or combos (work order 179). Below a full bar nobody sees that: it is the same enemy with
        # the same bar, and auto-wave played on against the shield
        held = wave == sub == 'same' and bool({rules.L_SHAPES, rules.SHAPES, *shield_counts.OPTIONS} & set(s.flags)) and not self._fell(verdict, bars)
        plan, took = m['plan'], m['took']
        stop = next((Why(code, text) for wrong, code, text in (
            (not settled, 'board_unsettled', 'the board did not settle'), (touch != 'sent', 'touch_unsure', 'the app is not sure of its touch'),
            (wave != 'same', self._enemy_code(verdict, bars), f'the wave is {wave}: {why_wave}'), (sub != 'same', self._enemy_code(verdict, bars), f'the enemy HP bar is {sub}: {why_sub}'),
            (not changed, 'board_same', 'the board did not change: no proof that the move was played'),
            (took is None, 'time_unknown', 'the app did not say how long the move took (down_to_up_ms)'),
            (took is not None and not plan['touch']['ms'] - 1 <= took <= plan['limit_ms'], 'time_wrong',
             f'the move took {took} ms: the list has {plan["touch"]["ms"]} ms and the game can end a move after {plan["limit_ms"]} ms'),
            (held, 'shield_held', 'no enemy HP bar is lower than before the move: the shield can still be there')) if wrong), None)
        s.text, reading = None, dict(m, after=frame, changed=changed)
        if stop is None and not arena:
            s.text, s.text_of = self.background.submit(turn.scan, frame, self._reader()), reading
            facts = dict(signal=verdict.text())
        else:   # in the arena always here: what the tools say after the move (status.py) decides if the next move needs a read
            # issue #152, L4: the picture before the still one can be the VICTORY banner that nobody has read, when the page after it is bright (a dark one never settles). On a stage, and only when no enemy HP bar is on
            # the two. Beside the other reading: the app waits 10 s for a result
            unread = settled and not (arena or seen or m['gone'] or m['prior'] is None or m['prior'] is m['reading'] or rules.bars(m['prior']))
            banner = self.background.submit(turn.scan, m['prior'], self._reader()) if unread else None
            text_stop, facts = self._text(s, dict(reading, banner=banner), data or turn.scan(frame, self._reader()))
            if facts['screen'] != 'battle':
                wave = sub = 'unknown'
                stop = text_stop
            elif self._bare(frame):   # work order 157: a flat bright board area below a living enemy. It was refused before (`bad_frame`), and it proves nothing about the wave
                wave, sub, why_wave, why_sub = 'unknown', 'unknown', 'no board is on the screen', 'no board is on the screen'
            stop = text_stop if facts['battle_over'] else stop or text_stop   # work order 157: the end of the battle is the reason, whatever else is wrong with that picture
            if arena:
                facts['read_defender'] = wave_change.unread(s.folder) is not None
        self._stage('judge', began)
        self._exit_line(s, 0 if settled and changed and touch == 'sent' else 3, f'The app reports: {touch}. settled={settled} board_changed={changed} down_to_up_ms={took}')
        s.move, s.last = None, frame
        board = settled and facts.get('screen', 'battle') == 'battle' and not self._bare(frame)   # a still board of a battle is on the picture
        played = board and changed and touch == 'sent'
        self._rests(s, m, frame, played)
        self._turn_used(s, changed if facts.get('screen', 'battle') == 'battle' else None)   # (a dialog covers runes: they are other pixels, and no proof that the move was played. No `screen`: another board that is still)
        self._another_battle(s, frame)
        if played:
            self._turned_after(s, m, frame)
        why = None if played or not board else 'the board did not change' if not changed else 'the app is not sure of its touch'   # issue #195, L1
        self._demands_after(s, m, frame if played else None, why, seen, 'the battle is over' if facts.get('battle_over') else f'wave {wave}')
        s.kept = {self.ids[-1]: ([shot], received)} if settled and stop is None else {}
        s.still_full = full and wave == 'same'   # (a frame that is no battle screen is `unknown` and has its own question)
        if wave == 'same' and (not self._unruled(s) or s.met is plan.get('frame')):   # (work order 162: a move on an enemy that is not surely the one of this wave does not make it that one: `_other_enemy`)
            s.met, s.unclear = frame, None
        if wave == 'same' and s.other is not None and s.other is plan.get('frame'):   # issue #174, B-L1: so does the picture after a move on him (his Go)
            s.other = frame
        if facts.get('battle_over'):   # work order 157: no plan in either mode before the wave step, and the next board is a new battle whatever the pictures say about the wave
            s.need_step = Why('battle_over', 'the battle is over')
        elif wave == 'changed':
            s.need_step = Why('wave_step', 'the wave changed: ' + verdict.reason)
        elif sub == 'ended':   # work order 138, point 11: no plan in either mode before the user has said `same` or `next`
            s.need_step = Why('hp_bar_ended', f'an enemy HP bar ended ({why_sub}): the same enemy with its next bar, or a new enemy')
        elif wave != 'same':
            # Review 138, M1: the fence of point 11 had a hole. A frame after a move that is no battle screen (the banner of the next battle, a dialog, the result screen, a team HP that cannot be
            # read) gave `unknown`, `unknown` and no `need_step`, also when a bar had ended behind it, and preview planned on. Now every answer that is not `the same wave` holds the next plan
            # in both modes: `wave` in the answer of `result` is `same` exactly when no wave step is needed.
            seen_as = facts.get('screen')
            s.need_step = Why('wave_unsure', 'the frame after the last move does not show surely that the same enemy stands there ('
                              + (f'the screen is no battle screen: {seen_as}' if seen_as not in (None, 'battle') else why_wave) + ')')
        if s.mode == 'auto-wave' and stop:
            s.stop = s.stop or stop
        s.after = stop if stop and stop.code != 'no_damage' else None   # (that one has a line of its own: `still_full`)
        if wave == 'same':
            s.stood = frame
        if stop:   # work order 138, point 5: in preview too. The word about the icon was the word about this enemy in this phase, after a move that was judged whole
            self._doubt(s, f'after the move: {stop}')
        return dict(wave=wave, sub_wave=sub, settled=settled, board_changed=changed, why=[f'wave {wave}: {why_wave}', f'HP bar {sub}: {why_sub}'], enemy_hp=rules.hp_text(seen), **facts, auto=self._auto(s))

    @staticmethod
    def _for_the_grid(plan):
        """The path of PLAN is one for the green grid: only its first batch clears, also when the picture after the move does not show the grid (issues #195, L1, and #202)."""
        return plan['grid_said'] or plan['call'].get('overlay') == 'grid'

    def _turned_after(self, s, m, frame):
        """Work order 173 (轉化): after a played move in which the first N touched runes turn: a line in actions.log that says which number of turned runes the board fits (N, one less, one more), and how the board
        would look with each of them (turned_runes.after_move). A card can count otherwise than the owner thinks: some such lines show it, never one alone. It waits until the answer has left, and it stops nothing."""
        name, text = m['name'], self._log_text(s, m['name'])
        if not plan_replay.turns(text):
            return
        grid = self._for_the_grid(m['plan'])

        def look():
            said = turned_runes.after_move(text, frame, grid)
            self._log(s, f'{name} | turned runes | {said or "not decided: the board after the move could not be read"}')
        self.later.append((s, look))

    def _demands_after(self, s, m, frame, why, seen, end):
        """Work orders 177 and 179: after a move for the shapes T or +, or for a shield that counts runes, groups or combos: ONE line in actions.log with what a live proof needs (first_live.HELD): the shapes of the first
        batch with their types and directions, or the numbers of the plan; if the runes that stay are where the plan has them on FRAME (None: there is no such picture, WHY: the words for it, see shape_groups.landing); and
        the HP bars of the enemies before the move and now (SEEN). A bar that fell, or an enemy that died, says that his shield took them. END: what became of the wave. Only for a kind that still needs its proof
        (`first_live.AFTER`). It waits until the answer has left, and it changes no answer."""
        plan = m['plan']
        needed = [word for word, kinds in first_live.AFTER.items() if set(kinds) & set(plan.get('first_live', ()))]   # (a move that a replay puts in has no plan of the solver: auto_stops.by_hand, replay_client.py)
        if not needed:
            return
        text, before, after = self._log_text(s, m['name']), rules.hp_text(m['bars']) or '?', rules.hp_text(seen) or '?'
        grid = self._for_the_grid(plan)
        lines = dict(shapes=lambda: shape_groups.after_move(text, frame, why, grid), shield=lambda: shield_counts.after_move(plan['asked'], text, frame, why, grid))
        for word in needed:
            def look(word=word):
                self._log(s, f'{m["name"]} | {word} | {lines[word]() or "the plan cannot be read again"} | enemy HP {before} -> {after} ({end})')
            self.later.append((s, look))

    # ---- work order 157: the end of a battle ------------------------------------------------------------------------------------------
    @staticmethod
    def _over(data):
        """The words of the text reading DATA that say it: the result page, the VICTORY banner, the loading screen after the last kill (turn.scan)."""
        return bool(data.get('result') or data.get('victory') or data.get('settling'))

    def _gone(self, frame, state, data):
        """True when FRAME, a picture after a move, shows no battle any more although the text reading DATA has no word for it (a reward screen, a black screen, a banner behind an effect): it has no
        board (`_bare`) and no enemy HP bar (an enemy skill that darkens the board leaves the bar: 0 of the 50 recorded dark frames has one), and STATE (seam.screen_state) is neither a battle screen
        nor a dialog. Not the page of a card (`card_name` of the text reading; work order 162, 2026-12-26 21:59): the game shows it after some wins, and then its loading screen before it has the word, but
        the owner can also open a page. Alone it is a question and no end. Not the banner of the next wave, and not a dim screen of the free stage on which the team is alive (there a dim key can also be a window or a banner). A screen with a board whose
        HP cannot be read is never this case: 3 of 44 recorded ones, all inside a battle."""
        hp = data.get('hp')
        waits = data.get('transition') or (data.get('preview') == 'busy' and not (hp and hp[0] == 0))
        return state in ('other', '?') and not waits and not data.get('card_name') and bool(self._bare(frame)) and not rules.bars(frame)

    def _watch_text(self, s, m, frame, since):
        """While the screen after a move is not settled: the text reading that ends the watch (the end of the battle, a dialog), or None. One reading at a time runs beside the answers. It takes 3 to 5 s
        and the app sends a picture about every 2 s, so WHICH picture is read decides if the end is seen: on a stage the VICTORY banner is the last picture with a board before the black screen (both
        battles of 2026-12-26). So the newest picture with a board waits (`unread`), it is read first when the screen goes dark, and then the dark ones. The FIRST dark picture waits too (`dark`; issue #152,
        REL2-L1): it is the loading screen with the word for the end, and the page of a new card that comes after it says nothing. A reading of a picture without a battle and without
        a word (`_gone`) is kept: at the decision, 30 s after the move, a dialog or a menu that came after it is no battle either (`_text`)."""
        data, bare = None, self._bare(frame)
        if s.text is not None and s.text.done():
            data, s.text = s.text.result(), None
            m['gone'] = m['gone'] or (m['reading'] is not None and self._gone(m['reading'], seam.screen_state(m['reading'], data), data))
            if not self._over(data) and status.screen_state(data) not in ('dialog', 'result'):
                data = None
        if not bare:
            m['unread'] = frame
        if not bare or rules.bars(frame):   # (a dark board below living enemies: the battle goes on)
            m['dark'] = None
        elif bare == 'dark' and m['dark'] is None:
            m['dark'] = frame
        waits = m['dark'] if m['dark'] is not False else None   # (False: it was read)
        picture = m['unread'] if m['unread'] is not None else waits if waits is not None else None if bare == 'flat' else frame
        if data is None and s.text is None and picture is not None and (bare or since > ASK_TEXT_S):
            if picture is waits:
                m['dark'] = False
            m['reading'], m['unread'] = picture, None
            s.text = self.background.submit(turn.scan, picture, self._reader())
        return data

    def _not_yet(self, s, why, again):
        """The answer of `result` when the move is not judged yet: `again_ms` and `again` ask for the next frame."""
        return dict(wave='unknown', sub_wave='unknown', settled=False, board_changed=None, why=[why], again_ms=again['after_ms'], again=again, auto=self._auto(s, Why(again['code'], f'{why}: send another frame')))

    @staticmethod
    def _fell(verdict, bars):
        """An enemy HP bar is lower than before the move: by its limits (wave_change.by_the_bar) or by its number. BARS: as `_enemy_code`."""
        before, after = ([enemy.active(lower, upper) for _, _, lower, upper in stack] for stack in bars)
        return bool(verdict.proof) or any('?' not in (was, now) and now < was for was, now in zip(before, after))

    @staticmethod
    def _enemy_code(verdict, bars):
        """The code (phone_texts.STOPS) of a wave or HP-bar answer that stops auto-wave. BARS: every bar before and after the move."""
        if verdict.changed == 'yes':
            return 'wave_changed'
        if verdict.sub_wave != 'same' and not all(map(wave_change.readable, bars)):
            return 'bar_unreadable'
        if verdict.sub_wave == 'ended':   # work order 138, point 12: the bar of the same enemy reads empty and stands at its place: the next move is the last hit
            alive = verdict.changed == 'no' and verdict.code == 'same' and not verdict.bar_changed and any(enemy.active(lower, upper) == 0 for _, _, lower, upper in bars[1])
            return 'last_hit' if alive else 'bar_ended'
        if verdict.code == 'counter':
            return 'count_stepped' if verdict.digits is False else 'count_scene'   # digits that nobody can read (a practice stage has none): the text for the phone must not say that an enemy died (issue #113)
        if verdict.code in ('between', 'picture'):
            return 'picture_moved'
        if verdict.sub_wave == 'unknown':
            before, after = ([enemy.active(lower, upper) for _, _, lower, upper in stack] for stack in bars)
            return 'no_damage' if verdict.sub_reason != wave_change.ROSE and any(a >= enemy.FRESH_PCT and b >= enemy.FRESH_PCT for a, b in zip(before, after)) else 'bar_unclear'
        return 'wave_unknown'

    def _reader(self):
        if self.reader is None:
            self.reader = seam.warm_up()
        return self.reader

    def _text(self, s, m, data):
        """(why auto-wave must stop, or None; facts for the answer) from the text reading of the frame after a move. It is the STATUS step of spin.sh: the wave state of the run folder comes from
        status.wave_signal (a dialog leaves the touch open, a banner asks for a read, the result screen ends the battle), and the STATUS line goes into actions.log."""
        state = seam.screen_state(m['after'], data)
        signal, lines = status.wave_signal(s.folder, m['after'], m['frame'], data, state, arena=m['arena'])
        # work order 157: the last two are about an earlier picture of this move, and only when the judged one shows neither a battle screen nor an enemy HP bar (issue #152, L1)
        over = self._over(data) or self._gone(m['after'], state, data) or (state != 'battle' and not rules.bars(m['after']) and (m['gone'] or bool(m.get('banner')) and self._over(m['banner'].result())))
        hp, old = data.get('hp') if state == 'battle' else None, s.last_hp
        good = bool(hp) and 0 <= hp[0] <= hp[1] and hp[1] > 0
        hit = (f'the team HP is more than {HIT_LIMIT} percent lower than at the end of the battle before: a hard hit, or another team' if s.hp_before else
               f'the last hit took more than {HIT_LIMIT} percent of the team HP')
        stop = next((Why(code, text) for wrong, code, text in (
            (over, 'battle_over', 'the battle is over'), (state != 'battle', 'no_battle_screen', f'the screen is no battle screen ({state})'),
            (data.get('transition'), 'wave_banner', 'the banner of a wave is on the screen'), (not good, 'team_hp_unread', 'the team HP cannot be read'),
            (good and 100 * hp[0] < s.floor * hp[1], 'team_hp_low', f'the team HP is below {s.floor} percent'),
            (good and old and 100 * (old[0] - hp[0]) > HIT_LIMIT * hp[1], 'hard_hit', hit)) if wrong), None)
        if s.hp_before and stop is not None and stop.code == 'hard_hit':   # issue #152, L2: the stop stays, and its words say what is known
            stop.phone = stop.words = phone_texts.HP_BEFORE
        s.last_hp, s.hp_before = (hp, False) if good else (old, s.hp_before)
        self._log(s, f'{m["name"]} | ' + status.line(data, state=state, changed='yes' if m['changed'] else 'no', enemy_hp=enemy.hp_text(m['after']) if state == 'battle' else None, wave_info=signal))
        for text in lines:
            self._log(s, 'bridge | ' + text)
        if over:
            self._log(s, f'{m["name"]} | the battle is over: ' + (', '.join(k for k in ('result', 'victory', 'settling') if data.get(k)) or f'no board on the screen, and it is no battle screen ({state})'))
        cv2.imwrite(str(s.folder / f'{m["name"]}.png'), m['after'], [cv2.IMWRITE_PNG_COMPRESSION, 1])
        return stop, dict(signal=signal, screen=state, battle_over=over, team_hp=list(hp) if good else None)

    def _join_text(self, s):
        """The text reading that ran beside this plan. auto-wave stops when it says so; preview gets the text. Returns warnings."""
        if s.text is None or s.move:
            return []
        reading, s.text = s.text, None
        began = time.perf_counter()
        stop, _ = self._text(s, s.text_of, reading.result())
        self._stage('text', began)
        if stop:
            self._doubt(s, f'after the last move: {stop}')
        if stop and stop.code == 'battle_over':   # work order 157 (review 138, R2-L4): in preview too. Before, the plan and its GO came with a warning
            s.need_step = Why('battle_over', 'the battle is over')
            raise self._ended(s)
        if stop and s.mode == 'auto-wave':
            raise Refusal('auto_stopped', f'after the last move: {stop}', why=stop)
        return ['after the last move: ' + stop] if stop else []
