"""Work order 136 (ED-0 of the board editor, issue #87): what would an answer from the phone open? Recorded planning frames through the real service. Replay only: no phone, no adb. No tool is changed.

    python bridge/editor_table.py --copy DIR [--without ID,ID]                 a copy of the saved answers of the user (`review` and `labelled`) in DIR: each command below reads such a copy
    python bridge/editor_table.py --list LIST                                  every recorded planning frame, one line of JSON each (the same picture once)
    python bridge/editor_table.py --frames LIST --store DIR --out ROWS         (1) how the plan of each frame ends today
    python bridge/editor_table.py --answers ROWS --store DIR --out TRIED       (2) each frame of ROWS that ends in `unknown_rune` or `answer_missing`: an answer for the cell that the PC names, and plan again
    python bridge/editor_table.py --saved ROWS --store DIR --out SAVED         (3) the saved rune answers of the user beside the colour that the reader gives for the same cell
    python bridge/editor_table.py --time ROWS --only NAMES --store DIR --out TIMES [--rounds 3]     (4) the time of a plan before and after a change of `provisional.jsonl` alone
    python bridge/editor_table.py --tables FILE [FILE ...]                     the tables of (1) to (4) from these files

--part I/N does every N-th line; each part that runs at the same time needs a copy of its own. --seconds S takes no new frame after S seconds, and the same command again goes on where it stopped (it
skips the frames of --out). All processes run below normal priority.
--without leaves saved answers out of the copy (the start of each ID): what would be open if the user had not given them?
The real answers of the user are refused as DIR and as the place of the LIST that --list writes and of the --out file, under each spelling of their path. A copy with a link in it is refused too,
also a hard link (a file with a second name). The tool does not start when git does not name the main folder of the project: then it cannot know the real answers.

An answer here is what the design of the editor (section 4.2) gives to an answer of the app: a provisional record for one cell of the planning frame, with the colour that the reader gave, normal or
enhanced, and no special handling. The record names a model of judge-policy.json (a judge record: it counts store-wide, as when the table was made; a record of the source `app` of work order 145
counts for its cell and board only, and its policy entry is closed), and `app_rule` stands in the place of the policy. The key `today` of a record says if the policy file of today lets it count on a
phone. The records go into the copy only, and the copy is put back after each frame.

The stand-in is put where the two readers of the answers take their list (judge_store.current -> usable -> listed -> base_decide; before work order 145 that place was judge_store.decide). Only the
policy is replaced. Every rule behind it is the real one: the store, rule b, KnownStates, and the mark guard of work order 148 (a provisional `normal` or `enhanced` counts only for a picture that
looks like a clean rune that the user confirmed), so a row of pass (2) says what the tools of today do with an answer that the policy lets count.

What is not as in a battle (review 136, L3): in the passes (1) and (2) the clock stands still, so a GO there says nothing about the limits of time (the age of a capture, the life of a frame ID).
A plan that needs several captures (GO and END marks) gets the one recorded picture several times. Pass (2) does not write the line of each use of an answer. Pass (4) has the real clock and writes
these lines. The text reader of the screen is a stand-in in every pass (class Desk).
"""
import argparse
from collections import Counter, defaultdict
import contextlib
import csv
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402  (the import path of the tools)
import board_answers  # noqa: E402
import clock as clocks  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import judge_policy  # noqa: E402
import judge_store  # noqa: E402
import known_states  # noqa: E402
import labelled  # noqa: E402
import nodepool  # noqa: E402
import numpy as np  # noqa: E402
import reduced_table  # noqa: E402
import replay_client  # noqa: E402
import replay_session  # noqa: E402
import review_queue  # noqa: E402
import special_cells  # noqa: E402
import turn  # noqa: E402

ASKED = ('unknown_rune', 'answer_missing')   # the refusals that name a rune the PC does not know
STATES = 20_000                              # the work of one search (the one of the tests of the bridge): the same on every run; a search that finds no path in it is asked again without the rules of the wave
MODEL = 'anthropic/claude-opus-5-5'          # a model of judge-policy.json: the store takes a record of a listed model only
COLOURS = tuple(v.lower() for v in turn.NAMES.values())
MOST = 30                                    # cells of a board
NEAR = 64                                    # levels between the mean colours of two cells: more is another board (it saves the comparison of all pixels)
SHEET = 'the answers of the sheet'
CHAINS = 'normal', 'enhanced', 'wrong normal', 'wrong enhanced'   # what pass (2) answers. `wrong` is the control: one answer with a colour that the reader did not give
CLOSED = 'an old answer for this place cannot be compared'
OPEN = 'answers-of-a-run-are-inside'          # a file beside the copy while it holds answers of a run
POLICY = 'base_decide'                       # the function of judge_store that says if a provisional record, looked at alone, can count: the readers of the answers take their list from it (judge_store.listed)


# ---- the copy of the saved answers ---------------------------------------------------------------------------------------------------
def same_place(one, other):
    """True when both names give one folder. The system says it (os.path.samefile), not the names: Path.resolve keeps `\\\\?\\` and the share `\\\\localhost\\C$` of Windows, and another case or
    `/System/Volumes/Data` in front on the Mac (review 165, L1). For a folder that is not there yet, only its name can decide."""
    try:
        return os.path.samefile(one, other)
    except OSError:
        return Path(one) == Path(other)


def main_data():
    """`phone/datasets` of the main folder of the project, as git names it (replay_session.main_folder). A ValueError when that folder is no main folder of this project: a copy of the source tree in no
    Git folder, or in the folder of another project, does not know where the real answers are, so nothing can be refused there (review 165 round 2, L1)."""
    main = replay_session.main_folder()
    if not (main / '.git').exists() or not (main / 'phone' / 'datasets' / 'review').is_dir():
        raise ValueError(f'git does not name the main folder of this project here ({main} has no .git or no answers of the user), so this tool cannot know the real answers: start it in the repository')
    return main / 'phone' / 'datasets'


def in_real_answers(path):
    """True when PATH, a file or a folder, also a new one, is a folder with the real answers of the user, lies in one, or holds one. These are `review` and `labelled` of this checkout and of its main
    folder (review_queue.real_stores), and of the folder that --copy reads: git names it, so it is found from a copy of the tree without its `.git` file too (L3)."""
    path = Path(path).resolve()
    stores = {*review_queue.real_stores(), (main_data() / 'review').resolve()}
    real = [folder for store in stores for folder in (store, store.parent / 'labelled')]
    return any(same_place(here, folder) for folder in real for here in (path, *path.parents)) or any(same_place(path, above) for folder in real for above in folder.parents)


def is_link(path):
    """True for a symbolic link, a junction of Windows, and a file with more than one name (a hard link: what is written into it is in the other file too; review 165 round 2, L2)."""
    path = Path(path)
    return path.is_symlink() or path.is_junction() or path.is_file() and path.stat().st_nlink > 1


def links_in(folder):
    """FOLDER when it is a link (is_link), else each link in it, at any place. No link is followed."""
    folder = Path(folder)
    if is_link(folder):
        yield folder
    elif folder.is_dir():
        for name in folder.iterdir():
            yield from links_in(name)


def no_real_store(folder, words):
    """`review` in FOLDER, with every link followed. A ValueError with WORDS when it is a real store of the answers of the user, lies in one, or holds one (in_real_answers). A ValueError too when the
    copy holds a link at any place (review 165, M1): through a link at `items` or `questions` the tool wrote its questions into the real store, and Answers.clear deleted there what was new, also a
    question of the user. A copy that --copy makes has no link. Each command that reads or writes a store asks this before it writes anything: `copy_store` and `answers_from`."""
    review = (Path(folder) / 'review').resolve()
    if in_real_answers(review):
        raise ValueError(words)
    link = next((found for name in ('review', 'labelled') for found in links_in(Path(folder) / name)), None)
    if link:
        raise ValueError(f'{link} is a link, and this tool writes and deletes in a copy: take a copy that --copy made (it has no link)')
    return review


def copy_store(to, without=''):
    """`review` and `labelled` of the main folder in TO. The originals are only read. WITHOUT: the starts of the IDs of the answers that the copy does not have (in both sheets), joined by commas."""
    no_real_store(to, '--copy names the real answers of the user: give a folder outside of them')
    real, to = main_data(), Path(to)
    for name in ('review', 'labelled'):
        shutil.copytree(real / name, to / name)
    for start in filter(None, without.split(',')):
        key, = (k for k in review_queue.sheet(to / 'review') if k.startswith(start))
        for path, column, value in ((to / 'review' / 'labels.csv', 'id', key), (to / 'labelled' / 'labels.csv', 'sample', labelled.sample_key(review_queue.item(to / 'review', key)))):
            with path.open(encoding='utf-8-sig', newline='') as sheet:
                reader = csv.DictReader(sheet)
                rows = [row for row in reader if row[column] != value]
            with path.open('w', encoding='utf-8', newline='') as sheet:
                writer = csv.DictWriter(sheet, fieldnames=reader.fieldnames, lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)


@contextlib.contextmanager
def answers_from(store):
    """The tools read their saved answers from the copy STORE. A real store is refused here, and the eval marker makes every writer of the tools refuse it too."""
    review = no_real_store(store, '--store names the real answers of the user: make a copy with --copy')
    if not (review / 'labels.csv').is_file():
        raise ValueError('--store: no copy there (make one with --copy)')
    if (review.parent / OPEN).exists():
        raise ValueError('--store: a run was stopped while its answers were in this copy: make a new copy with --copy')
    with patch.dict(os.environ, {'TOS_REVIEW': str(review), review_queue.SANDBOX_ENV: '1'}), patch.object(known_states, 'REVIEW', review):
        yield review


def app_rule(review, record, policy, klass):
    """In the place of judge_store.base_decide (POLICY): the rule of the design for an answer of the app (section 4.2): one of the six colours, normal or enhanced, no special handling. The colour
    is not compared here (rule b of turn.ordinary compares it with the label of the reader)."""
    ok = record['base'] in COLOURS and record['states'] in (['normal'], ['enhanced']) and record['handling'] == review_queue.ORDINARY
    return ok, '' if ok else 'not an answer that the app can give'


def stand_in():
    """A patch: `app_rule` in the place of the policy, where the readers of the answers ask it. Before work order 145 that place was judge_store.decide; a patch there changes nothing for them now."""
    return patch.object(judge_store, POLICY, app_rule)


# ---- the recorded planning frames ----------------------------------------------------------------------------------------------------
def recorded(shots):
    """Every planning frame of the phone in the run folders: the reference of a spin.sh move or of a drag with a typed plan (actions.log), the frames of turn.py (turns.jsonl), and the frames that the app
    sent (the folder `bridge`: a session of the service has the form of a spin.sh run)."""
    for top in (*reduced_table.folders(shots), shots / 'bridge'):
        for root, below, names in os.walk(top):
            below.sort()
            folder, place = Path(root), Path(root).relative_to(shots).as_posix()
            if 'actions.log' in names:
                for t in replay_session.parse_actions(folder):
                    if t.ref and (folder / t.ref).is_file():
                        live = folder / t.gate['id'] if t.gate and (folder / t.gate['id']).is_file() else None
                        yield dict(name=f'{place}/{t.name}', file=f'{place}/{t.ref}', kind='the app' if top.name == 'bridge' else 'spin.sh' if t.kind == 'spin' else 'typed plan', options=t.options, then=replay_session.live_state(t),
                                   live=live and live.relative_to(shots).as_posix())
            if 'turns.jsonl' in names:
                for line in (folder / 'turns.jsonl').read_text(encoding='utf-8').splitlines():
                    row = json.loads(line)
                    if row.get('image') and (folder / row['image']).is_file():
                        yield dict(name=f'{place}/{Path(row["image"]).stem}', file=f'{place}/{row["image"]}', kind='turn.py', options=row.get('flags') or [], then=str(row.get('reason') or 'played')[:120], live=None)


def pixels(path):
    """The raw bytes of a recorded frame, as the app sends it, or None for a picture that the recorder did not make (a native picture: the service takes no such frame for a plan)."""
    raw, _, kind = seam.decode(path.read_bytes())
    return raw if kind in ('raw', 'png540') else None


def listed(shots):
    """`recorded`, the same picture once (the one of a tool with options before a typed plan), each with the name of its board: the first of these frames that shows the same board (for the gate:
    drag.changed_cells), in any run folder. Some stages start with the same board each time."""
    seen, shown = {}, []   # shown: (name, file, the mean colour of each of the 30 cells) of every board
    for case in recorded(shots):
        raw = pixels(shots / case['file'])
        if raw is None:
            continue
        key = sha256(raw).hexdigest()
        if key in seen:
            one = seen[key]
            one['live'] = one['live'] or case['live']
            better = one['kind'] == 'typed plan' != case['kind']
            one['also'].append(one['name'] if better else case['name'])
            if better:
                one.update({k: case[k] for k in ('name', 'kind', 'options', 'then')})
            continue
        board = drag.board(drag.raw_frame(raw))
        look = board.reshape(5, 90, 6, 90, 3).mean(axis=(1, 3))
        same = next((name for name, file, other in shown if np.abs(other - look).max() < NEAR and reduced_table.same_board(drag.board(drag.raw_frame(pixels(shots / file))), board)), None)
        if same is None:
            shown.append((case['name'], case['file'], look))
        seen[key] = dict(case, board=same or case['name'], also=[])
    return list(seen.values())


# ---- what a refusal says ---------------------------------------------------------------------------------------------------------------
def said(text, rows=None):
    """(by which check, [(cell, label of the reader or None)]) of the TEXT of a refusal. The checks in their order: `reader` (it flags the cell, and no search is made), `cell check` (turn.ordinary, after
    the search), `gate` (the early check before the touch: special_cells.PreTouch), `state NAME` (the user has never answered for this state), `other`. ROWS: the board as the solver read it, for the
    check that names a cell without its label."""
    found = re.search(r'ABORT=unknown-or-special ([0-5],[0-4]):(\S+)', text)
    if found:
        return 'reader', [(found[1], found[2])]
    found = re.search(r'unknown_or_special_cell:([0-5],[0-4])', text)
    if found:
        x, y = map(int, found[1].split(','))
        return 'cell check', [(found[1], rows[y][x] if rows else None)]
    found = re.search(r'without a user answer: (.*?)\. No touch', text)
    if found:
        return 'gate', re.findall(r'([0-5],[0-4]):(\S+) \(', found[1])
    found = re.search(r'([a-z_]+)_answer_missing:((?:[0-5],[0-4] ?)+)', text)
    if found:
        return f'state {found[1]}', [(cell, None) for cell in found[2].split()]
    return 'other', []


def colours_of(label):
    """The colours that a LABEL of the reader names, best first: `Dark+` one, `Badge?Heart/Fire` two, `Hurricane` none."""
    return [name.lower() for name in re.findall('|'.join(turn.NAMES.values()), label or '')]


def look_of(label):
    """What the reader calls the rune, without its colour: `plain`, `X^` (X: a colour), `Badge?X/X`, `Hurricane` ..."""
    return 'no label' if not label else 'plain' if label in special_cells.PLAIN else re.sub('|'.join(turn.NAMES.values()), 'X', label)


def group_of(stop):
    """(by which check, what the reader says about the named cells) of a STOP: the line of the tables that it belongs to."""
    return stop['check'], 'eye badge, colour not sure' if 'race_badge' in stop['text'] else ' and '.join(sorted({look_of(label) for _, label in stop['cells']}))


def outcome(stop, then, given=()):
    """What came of an answer for the cells of STOP: `path` (a plan, and the GO of the early check), another cell, a cell that has an answer already (GIVEN: all of them), or the code of another refusal."""
    if then['code'] not in ASKED:
        return then['code'] if then['code'] == 'path' else f'{then["code"]} ({"after" if then["planned"] else "before"} a plan)'
    if {cell for cell, _ in then['cells']} - {cell for cell, _ in stop['cells']} - set(given):
        return 'next cell'
    return 'same cell' if then['check'] == stop['check'] else f'same cell, now by the {then["check"]}'


# ---- the service and the app ------------------------------------------------------------------------------------------------------------
class Desk:
    """The real service of the bridge in this process, with the answers of a copy, and an app that asks it (preview). The text reading of the screen is a stand-in (no plan here depends on it)."""
    SCREEN = dict(warnings=[], result=False, dialog=[], buttons=[], transition=False, hp=(900, 1000), enemy_cd=None, cd_complete=False)

    def __init__(self, shots, review, runs, states=STATES, clock=None):
        self.shots, self.review, self.clock = shots, review, clock or clocks.Hand()
        self.service = replay_client.Service(runs, warm=False, clock=self.clock, speeds=dict(full=(('--search-ms=0', f'--search-states={states}'), None)))
        self.bridge = self.service.bridge
        self.bridge.seam.pool, self.bridge.reader = nodepool.Pool(), object()   # ready node processes, no text reader
        self.app, self.covered, self.marks = self.service.app(), [], 0
        self.patches = [patch.object(turn, 'scan', lambda *_: dict(self.SCREEN)), patch.object(special_cells.PreTouch, '_require', self._require(special_cells.PreTouch._require))]
        for p in self.patches:
            p.start()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()
        self.app.http.close()
        self.service.__exit__()

    def _require(self, real):
        """The gate, with a note of the cells that it lets pass because an answer names exactly these pixels."""
        def require(pre, full, cells):
            real(pre, full, cells)
            self.covered += [f'{x},{y}' for x, y, _ in cells]
        return require

    @property
    def session(self):
        return self.bridge.session

    def another(self, raw):
        """The same picture as a new capture."""
        self.marks += 1
        return replay_client.another(raw, 1 + self.marks % 250)

    def start(self, case, rules=True):
        """A session with the recorded options of CASE as far as the app can set them. RULES false: without the rules of the wave. Returns the options that were left out."""
        old = self.session
        fields, left = replay_client.fields_of(replay_session.Turn(name='', options=case['options']))
        flags = fields['flags']
        for typed in ('--beam', '--max-path'):   # the size of the old search
            flags.pop(typed, None)
        if '--use-team-ignores' in left and 'team' in fields:   # a field of the session, as --team
            left.remove('--use-team-ignores')
            fields['use_team_ignores'] = True
        if not rules:
            left, fields = left + [f'{k}={v}' for k, v in flags.items()], dict(flags={'--shield-rule': 'keep_one'})
        try:
            self.app.start(**fields)
        except ValueError as error:   # a team that is no complete profile, a defender that is not in the list
            left = left + [f'{k}={v}' for k, v in fields.items() if k != 'flags'] + [str(error)[:120]]
            fields = dict(flags=flags)
            self.app.start(**fields)
        if old:   # 2 MB for each plan
            shutil.rmtree(old.folder, ignore_errors=True)
        self.fields = fields
        return left

    def ask(self, case, rules=True):
        """The answer of the service for the planning frame of CASE in a new session, with the rules of that session (`flags`) and the recorded options that were left out (`left`)."""
        raw = pixels(self.shots / case['file'])
        left = self.start(case, rules)
        if replay_client.arena(raw) or 'defender' in self.fields:   # the first wave of the arena, or a defender that the operator named: the user has read the enemy
            self.app.read(self.another(raw), self.fields.get('defender', 'unlisted'))
        return dict(self.told(lambda: self.app.plan(raw), raw), left=left, flags=self.fields['flags'])

    def told(self, call, raw=None):
        """The answer of CALL as one row: a path, or the refusal with its cells; and what the saved answers did for it."""
        log, self.covered = self.session.folder / 'actions.log', []
        before = log.stat().st_size
        answer = call()
        if 'need' in answer and raw is not None:   # GO and END marks are read over several captures: the recording has one
            answer = self.app.plan(*(self.another(raw) for _ in range(answer['need']['frames'])))
        with log.open(encoding='utf-8') as text:
            text.seek(before)
            lines = text.read()
        plan = self.session.folder / f't{self.session.turn:03d}.log'
        facts = replay_session.plan_facts(plan.read_text(encoding='utf-8-sig', errors='replace') if plan.is_file() else '')
        refused = answer.get('refused') or {}
        check, cells = said(refused.get('text', ''), facts['rows'])
        row = dict(code=refused.get('code', 'path' if 'plan' in answer else 'need'), text=refused.get('text', '')[:400], check=check if refused else None, cells=cells or [(c, None) for c in refused.get('cells', ())],
                   planned=facts['path'] is not None, ms=answer.get('ms'),
                   by_answer=dict(solver=re.findall(r'cell ([0-5],[0-4]): read as \S+, passed to the solver as \w+ \(rule b', lines), check=re.findall(r'cell ([0-5],[0-4]) \w+: accepted by rule b', lines), gate=sorted(set(self.covered))))
        if 'plan' in answer:
            row.update(plan=answer['plan'], letters=answer['board'])
        if answer.get('frame_ids'):
            self.frame = answer['frame_ids'][0]
        return row

    def again(self):
        """The plan once more on the frame of the last `ask`, by its ID, as after an answer of the app (design, section 3.4)."""
        return self.told(lambda: self.app.plan(frame=self.frame))

    def confirm(self, plan, live):
        """The check before the touch on the LIVE frame, as one row: code `go` or the one of the refusal. After a GO the app says that it did not touch."""
        answer = self.app.confirm(plan, lambda: live)
        if answer.get('go'):
            self.app.result(plan, None, touch='not_sent')
        refused = answer.get('refused') or {}
        return dict(code=refused.get('code', 'go'), text=refused.get('text', '')[:200], age_ms=answer.get('age_ms'), ms=answer.get('ms'))


# ---- (2) an answer for every cell that the PC names --------------------------------------------------------------------------------------
class Answers:
    """The answers of the app in the copy REVIEW: an item for the cell, as the pane tool makes it (ask_user.ask), and a provisional record (judge_store.put). `clear` takes them back."""

    def __init__(self, review, pictures):
        import ask_user   # not above: at its import it looks where the data of the main folder is
        self.review, self.pictures, self.make = review, pictures, ask_user.ask
        self.sheets = {path: path.read_bytes() for path in (review / 'labels.csv', review / judge_store.STORE) if path.is_file()}
        self.before = {folder: set(os.listdir(folder)) for folder in (review, review / 'items', review / 'questions')}
        self.policy, self.decide, self.uses = judge_policy.load(), getattr(judge_store, POLICY), []   # the real policy of today, for the key `today` (taken before `count` puts the stand-in there)

    @contextlib.contextmanager
    def count(self):
        """The answers count by the rule of the design; at the end the copy is as it was. The line of each use is kept here and not written: the file of the uses lies in the review folder, and each new
        line makes the service read every saved answer again (what this costs: `--time`)."""
        with stand_in(), patch.object(judge_store, '_append', lambda _review, _name, line: self.uses.append(line)):
            try:
                yield self
            finally:
                self.clear()

    def picture(self, raw):
        """The PNG of a raw frame that the items of its cells cite."""
        path = self.pictures / f'{sha256(raw).hexdigest()[:16]}.png'
        if not path.is_file():
            cv2.imwrite(str(path), drag.raw_frame(raw))
        return path

    def still_a_copy(self):
        """A RuntimeError when a link came to the place of a folder or a sheet of the copy while the run goes on (review 165 round 2, L3): the run ends, and nothing is written or deleted through it."""
        link = next((place for place in (*self.before, *self.sheets) if is_link(place)), None)
        if link:   # no ValueError: main() takes one for a request that the service refuses, and goes on
            raise RuntimeError(f'{link} is a link now: nothing was written or deleted there. Make a new copy with --copy')

    def clear(self):
        """The copy as it was."""
        self.still_a_copy()
        for path, content in self.sheets.items():
            if path.read_bytes() != content:
                path.write_bytes(content)
        for folder, names in self.before.items():
            for name in set(os.listdir(folder)) - names:
                shutil.rmtree(folder / name) if (folder / name).is_dir() else (folder / name).unlink()
        (self.review.parent / OPEN).unlink(missing_ok=True)

    def give(self, picture, cell, colour, state):
        """An answer for CELL of the frame PICTURE. dict(refused: why the store takes no such record; today: why judge-policy.json lets it not count on a phone); '' where it does. The store says `the user
        answered the same rune` also when it cannot compare the frame of an old answer with this one (judge_store.same_rune, unreadable=True): then no record is taken for this place of ANY board."""
        self.still_a_copy()
        (self.review.parent / OPEN).touch()
        _, (key,) = self.make(picture.parent, [cell], image=picture.name, review=self.review, reask=True)
        record = judge_store.make_record(key, MODEL, dict(base=colour, states=[state], handling=review_queue.ORDINARY, confidence=1, reason='work order 136: as an answer of the app'))
        try:
            judge_store.put(self.review, record)
        except judge_store.StoreError as error:
            told = any(other != key and judge_store.user_answered(row) and judge_store.same_rune(self.review, key, other) for other, row in review_queue.sheet(self.review).items())
            return dict(refused='the user has answered this rune' if told else CLOSED if 'the same rune' in str(error) else 'another reason', said=str(error)[:200], today='')
        return dict(refused='', today=self.decide(self.review, record, self.policy, 'phone')[1])


def chain(desk, answers, raw, start, colour_of, state, live=None, most=MOST):
    """START is a plan on the frame RAW that stopped on cells that the PC does not know. An answer for each of them, the plan again, and so on until a path, another stop, or a stop that names no new
    cell. COLOUR_OF(label): the colour of the answer. After a path also the check before the touch, on LIVE (the recorded live capture of this board) or on RAW again. Returns one row for each round of
    answers: dict(answers, came = `outcome`, then = how the plan now ends, doors = the checks that used an answer)."""
    now, given, rounds = start, set(), []
    with answers.count():
        while now['code'] in ASKED and len(rounds) < most:
            new = [dict(cell=cell, label=label, colour=colour_of(label)) for cell, label in now['cells'] if cell not in given]
            if not new:
                break
            given |= {one['cell'] for one in new}
            put = [dict(one, **answers.give(answers.picture(raw), one['cell'], one['colour'], state)) for one in new]
            if all(one['refused'] for one in put):
                rounds.append(dict(answers=put, came=f'no record: {put[0]["refused"]}', then=now, doors=[]))
                break
            answers.uses, stop = [], now
            now = desk.again()
            rounds.append(dict(answers=put, came=outcome(stop, now, given), then=now, doors=sorted({use['what'] for use in answers.uses})))
        if now['code'] == 'path':
            now['confirm'] = dict(desk.confirm(now['plan'], desk.another(live or raw)), live='the recorded live capture' if live else 'the planning picture again')
    return rounds


# ---- the passes (1) and (2) -------------------------------------------------------------------------------------------------------------
def quiet():
    """This process and every process that it starts run below normal priority."""
    if sys.platform == 'win32':
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    cv2.setNumThreads(1)


def first(desk, case):
    """(1) How the plan of one recorded frame ends today."""
    row = desk.ask(case)
    if row['code'] not in ('path', *ASKED):   # another stop comes first: what is behind it, without the rules of the wave?
        behind = desk.ask(case, rules=False)
        if behind['code'] != row['code']:
            row['behind'] = {k: behind[k] for k in ('code', 'text', 'check', 'cells', 'by_answer', 'flags')}
    if row['code'] in ASKED or (row.get('behind') or {}).get('code') in ASKED:
        with contextlib.suppress(special_cells.Refused):   # every cell that the reader does not take for a plain rune
            row['flagged'] = [(f'{x},{y}', label) for x, y, label in special_cells.inspect(drag.raw_frame(pixels(desk.shots / case['file']))) or []]
    return dict({k: case[k] for k in ('name', 'file', 'kind', 'options', 'then', 'live', 'board')}, **row)


def asked(row):
    """The stop of a row of --frames that names a rune the PC does not know: the row itself, or what is behind another stop, or None."""
    return next((stop for stop in (row, row.get('behind') or {}) if stop.get('code') in ASKED), None)


def tried(desk, answers, case, chains, most=MOST):
    """(2) What the answers of the app open on the frame of CASE (a row of --frames that `asked` names). One row for each of CHAINS, with at most MOST rounds of answers."""
    raw, live = pixels(desk.shots / case['file']), pixels(desk.shots / case['live']) if case['live'] else None
    start = desk.ask(case, rules=case['code'] in ASKED)
    row = dict({k: case.get(k) for k in ('name', 'file', 'kind', 'then', 'board', 'flagged')}, first=case['code'], start=start)
    if (start['code'], start['text']) != (asked(case)['code'], asked(case)['text']):
        yield dict(row, chain=None)   # not the stop of (1)
        return
    reader = lambda label: (colours_of(label) or COLOURS)[0]   # noqa: E731  a label without a colour: Water, one of the six keys
    foreign = lambda label: next(c for c in COLOURS if c not in colours_of(label))   # noqa: E731
    for name in chains:
        control, state = name.startswith('wrong '), name.split()[-1]
        yield dict(row, chain=name, rounds=chain(desk, answers, raw, start, foreign if control else reader, state, live, 1 if control else most))


# ---- (3) the saved answers of the user beside the reader -----------------------------------------------------------------------------------
def reading(frame):
    """{'x,y': (label, sure)} of the 30 cells as the reader of the board (autospin.js) names them, before any mark of another reader. SURE: a plain rune for the reader. {} when it names no cell."""
    out = {}
    for more in ([], ['--outline-ignored']):   # on a board with a shape the reader names the cells only when it is asked to
        ran = subprocess.run(['node', str(turn.PHONE / 'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb', *more], input=turn.frame_input(frame), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        text = ran.stdout.decode('utf-8', 'replace')
        plain, named = (re.search(rf'^\[TOS\] {line}=(\S+)', text, re.M) for line in ('ORDINARY_CELLS', 'CELL_RGB'))
        cells = [(name, True) for name in plain[1].split(',')] if plain else [(c.split(':')[0], c.endswith(':0') and c.split(':')[0] in special_cells.PLAIN) for c in named[1].split(',')] if named else []
        if len(cells) == MOST:
            return {f'{i % 6},{i // 6}': cell for i, cell in enumerate(cells)}
    return out


def beside(user, label, sure):
    """An answer of the user (his colour USER) beside the LABEL of the reader."""
    read = colours_of(label)
    return dict(reader=label, sure=sure, says='same' if read[:1] == [user] else 'other colour' if read else 'no colour')


def saved(review):
    """(3) Every rune answer of the user in the sheet (the newest one for a cell of a frame), beside what the reader says about that cell of that frame."""
    newest, frames = {}, {}
    for key, row in review_queue.sheet(review).items():
        if judge_store.user_row(review, key, {key: row}) is None:
            continue
        meta = review_queue.item(review, key)
        cell = meta['files'].get('pre'), f'{meta["col"]},{meta["row"]}'
        if meta['kind'] == 'cells' and (cell not in newest or newest[cell][0]['time'] < row['time']):
            newest[cell] = row, meta
    for (path, cell), (row, meta) in sorted(newest.items()):
        out = dict(frame='/'.join(Path(path).parts[-2:]), cell=cell, user=row['label'], handling=row['handling'], held=review_queue.state_hold(row['state'], row['handling']) or '')
        if path not in frames:
            image = cv2.imread(path) if Path(path).is_file() and sha256(Path(path).read_bytes()).hexdigest() == meta['frame'] else None
            frames[path] = None if image is None else (reading(image), image.shape[0] == 2340)
        if frames[path] is None or cell not in frames[path][0]:
            yield dict(out, says='not read')   # the picture is gone or another one, or the reader names no cell of it
        else:
            yield dict(out, native=frames[path][1], **beside(row['base'], *frames[path][0][cell]))


def in_force(shots, review, case):
    """(3) The saved answers that rule b of the cell check finds for the board of the planning frame of CASE (the same cell, the same pixels, the 30 cells of the board unchanged), beside the reader."""
    frame = drag.raw_frame(pixels(shots / case['file']))
    found = board_answers.recent(review, board=turn.tiles(drag.board(frame)), similar=turn.answer_pixels)
    labels = reading(frame) if found else {}
    return [dict(frame=case['name'], board=case['board'], cell=f'{a["col"]},{a["row"]}', user=f'{a["colour"].lower()}:{a["state"]}', **beside(a['colour'].lower(), *labels.get(f'{a["col"]},{a["row"]}', ('', False)))) for a in found]


# ---- (4) the time of a plan ---------------------------------------------------------------------------------------------------------------
class Load:
    """The share of all processors that was busy since the last question, in percent (Windows; None elsewhere)."""

    def __init__(self):
        self.last = self._times()

    @staticmethod
    def _times():
        if sys.platform != 'win32':
            return 0, 0
        idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))   # the kernel time holds the idle time
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
        return idle.value, kernel.value + user.value

    def __call__(self):
        before, self.last = self.last, self._times()
        idle, everything = (b - a for a, b in zip(before, self.last))
        return round(100 * (1 - idle / everything)) if everything else None


def timed(desk, answers, case, rounds):
    """(4) The time of a plan on the frame of CASE with the saved answers in memory, and after a change of provisional.jsonl alone. A frame that an answer of the app opens: also the plans that rest on
    this answer, and the check before the touch. One row for each measurement, with the load of the machine while it ran."""
    raw, clock, load = pixels(desk.shots / case['file']), clocks.Steady(), Load()
    old = next(key for key, record in judge_store.load(answers.review).items() if record['status'] == 'provisional')

    def one(what, call):
        load()
        began = clock.stamp()
        row = call()
        return dict(frame=case['name'], round=n, what=what, code=row.get('code'), ms=row.get('ms') or {}, wall_ms=round((clock.stamp() - began) / 1e6), busy=load()), row
    for n in range(1, rounds + 1):
        answers.clear()
        start = desk.ask(case, rules=case['code'] in (*ASKED, 'path'))
        yield one('the answers in memory', desk.again)[0]
        judge_store.set_status(answers.review, old, 'provisional')   # the writer of the store: one old record again, no other file
        yield one('after a change of provisional.jsonl alone', desk.again)[0]
        yield one('the next plan', desk.again)[0]
        if start['code'] not in ASKED:
            continue
        plan, given = start, set()
        with stand_in():   # as `Answers.count`, but each use is written as the tools write it
            while plan['code'] in ASKED and (new := [(cell, label) for cell, label in plan['cells'] if cell not in given]):
                for cell, label in new:
                    given.add(cell)
                    state = 'normal' if plan['check'] == 'cell check' else 'enhanced'
                    yield one('the record of one answer (item and store)', lambda: answers.give(answers.picture(raw), cell, colours_of(label)[0], state))[0]   # noqa: B023  called at once
                row, plan = one('the first plan after an answer', desk.again)
                yield row
            row, plan = one('the next plan with the answers, no file changed by hand', desk.again)
            yield row
            for attempt in (1, 2, 3) if plan['code'] == 'path' else ():   # the app captures again when the frame was too old
                row, live = one(f'the check before the touch, try {attempt}', lambda: desk.confirm(plan['plan'], desk.another(raw)))   # noqa: B023
                yield dict(row, text=live['text'], age_ms=live['age_ms'])
                if live['code'] != 'capture_too_old':
                    break
        with answers.count():   # the same with the uses kept in memory
            desk.again()
            row, plan = one('the next plan with the answers, their uses not written', desk.again)
            yield row
            if plan['code'] == 'path':
                row, live = one('the check before the touch, their uses not written', lambda: desk.confirm(plan['plan'], desk.another(raw)))   # noqa: B023
                yield dict(row, text=live['text'], age_ms=live['age_ms'])
    answers.clear()


# ---- the tables ---------------------------------------------------------------------------------------------------------------------------
def table(title, head, lines):
    print(f'\n**{title}**\n\n| ' + ' | '.join(head) + ' |\n|' + '---|' * len(head))
    for line in lines:
        print('| ' + ' | '.join(str(part).replace('|', '/') for part in line) + ' |')


def counted(values):
    """`path 12, next cell 3`: the VALUES, the most frequent first."""
    return ', '.join(f'{value} {n}' for value, n in Counter(values).most_common()) or '-'


def boards(rows):
    return len({row['board'] for row in rows})


def grouped(rows, stop_of):
    """[(group, the rows of it)], the largest group first."""
    out = defaultdict(list)
    for row in rows:
        out[group_of(stop_of(row))].append(row)
    return sorted(out.items(), key=lambda item: (-len(item[1]), item[0]))


def table_frames(rows):
    ends = defaultdict(list)
    for row in rows:
        ends[row['code']].append(row)
    table(f'(1) How the plan of {len(rows)} recorded planning frames ({boards(rows)} boards) ends', ('the plan ends in', 'frames', 'boards', 'the same frames without the rules of the wave, where that ends in another way'),
          [(code, len(mine), boards(mine), counted(row['behind']['code'] for row in mine if row.get('behind'))) for code, mine in sorted(ends.items(), key=lambda item: -len(item[1]))])
    stops = [row for row in rows if asked(row)]
    lines = []
    for (check, look), mine in grouped(stops, asked):
        flagged = [len(row.get('flagged') or ()) for row in mine]
        lines.append((asked(mine[0])['code'], check, look, len(mine), boards(mine), counted(len(asked(row)['cells']) for row in mine), f'{statistics.median(flagged):g}, {max(flagged)}'))
    table(f'(1) The stops that name a rune: {len(stops)} frames ({boards(stops)} boards), {sum(row["code"] in ASKED for row in stops)} of them with the rules of the wave',
          ('code', 'check', 'the reader says', 'frames', 'boards', 'cells that the text names: frames', 'cells that the reader flags on the board: median, most'), lines)
    helped = [row for row in rows if row['code'] == 'path' and any(row['by_answer'].values())]
    print(f'\nA path today that rests on a saved answer of the user for a cell of that very board: {len(helped)} frames ({boards(helped)} boards): ' + ', '.join(f'{door} {sum(bool(row["by_answer"][door]) for row in helped)}' for door in ('solver', 'check', 'gate')))


def table_tried(rows):
    odd = sorted({row['name'] for row in rows if not row['chain']})
    if odd:
        print(f'\nNOT the stop of (1) when it was asked again: {odd}')
    frames = {}
    for row in rows:
        if row['chain']:
            frames.setdefault(row['name'], dict(row))[row['chain']] = row['rounds']
    part = sorted(name for name, row in frames.items() if not set(CHAINS) <= set(row))
    if part:
        print(f'\nNOT complete: {len(part)} frames do not have each of the answers {", ".join(CHAINS)} (the same command again goes on there): {part}')
    frames = list(frames.values())
    came = lambda mine, name, n: counted(row[name][n]['came'] for row in mine if name in row)   # noqa: E731
    lines = []
    for (check, look), mine in grouped(frames, lambda row: row['start']):
        for state in ('normal', 'enhanced'):
            opened = [row[state] for row in mine if state in row and row[state][-1]['came'] == 'path']
            confirmed = [rounds[-1]['then']['confirm'] for rounds in opened]
            lines.append((check, look, f'{len(mine)} ({boards(mine)})', state, came(mine, state, 0), came(mine, state, -1), counted(sum(len(r['answers']) for r in rounds) for rounds in opened),
                          counted(f'{c["code"]} on {c["live"]}' for c in confirmed), came(mine, f'wrong {state}', 0)))
    table(f'(2) An answer for the named cell, {len(frames)} frames ({boards(frames)} boards)', ('check', 'the reader says', 'frames (boards)', 'answer', 'after the first answer', 'at the end', 'answers until the path: frames', 'check before the touch', 'control: a colour that the reader did not give'), lines)
    first = [row['first'] for row in frames if 'first' in row]
    print(f'\nHow the plan of these frames ends with the recorded rules: {counted(first)}. A frame with another end than {" or ".join(ASKED)} names a rune only without the rules of the wave')
    ends = lambda row: [row[state][-1]['came'] for state in ('normal', 'enhanced') if state in row]   # noqa: E731
    open_ = sorted(row['name'] for row in frames if 'path' not in ends(row) and any(came in (f'no record: {CLOSED}', 'next cell') for came in ends(row)))
    print(f'NOT decided with this store: {len(open_)} frames: the store takes no record for one cell ({CLOSED}), or the last answer that --most allows named one more cell: {open_}')
    lines, used = [], defaultdict(set)
    for state in ('normal', 'enhanced'):
        rounds = [(row['name'], r) for row in frames for r in row.get(state, ())]
        given = [one for _, r in rounds for one in r['answers']]
        lines.append((state, len(given), sum(bool(one['refused']) for one in given), sum(not one['refused'] and not one['today'] for one in given), counted(one['refused'] or re.sub('(?:' + '|'.join(COLOURS) + ')(?= )', '..', one['today'])[:90] for one in given if one['refused'] or one['today'])))
        for name, r in rounds:
            for door in r['doors']:
                used[state, re.sub(r'(?:for cell )?[0-5],[0-4]|(?:' + '|'.join(turn.NAMES.values()) + ')(?=/)', '..', door)].add(name)
    table('(2) The records', ('state', 'records', 'not taken by the store', 'would count on a phone with the policy file of today', 'why not'), lines)
    table('(2) Which rules read the records (the line that the tools log for each use)', ('state', 'use', 'frames'), [(state, door, len(names)) for (state, door), names in sorted(used.items())])


def table_saved(rows):
    sheet, plans = ([one for row in rows if (row['name'] == SHEET) == wanted for one in row['saved']] for wanted in (True, False))
    print(f'\n(3) reads the sheet of the user ({len(sheet)} rune answers on {len({one["frame"] for one in sheet})} frames) and {len(rows) - 1} planning frames')
    kind = lambda row: 'not read' if row['says'] == 'not read' else f'{"sure" if row["sure"] else "not sure"}: {row["says"]}'   # noqa: E731
    lines = []
    for title, mine in (('the rune answers of the sheet, on the frame of the question', sheet), ('the planning frames of (1) with a saved answer in force for their board (rule b)', plans)):
        found = defaultdict(list)
        for row in mine:
            found[kind(row)].append(row)
        lines += [(title, says, len(group), len({row.get('board', row['frame']) for row in group})) for says, group in sorted(found.items())]
    table('(3) What the reader says about a cell that the user has answered', ('cells', 'the reader is: its colour is', 'cells', 'boards'), lines)
    table('(3) Each cell where the colours differ', ('frame', 'cell', 'the user', 'the reader'), [(row['frame'], row['cell'], row['user'], row['reader']) for row in sheet + plans if row['says'] == 'other colour'])


def table_times(rows):
    found = defaultdict(list)
    for row in rows:
        found[row['frame'], row['what']].append(row)
    show = lambda mine, value: ' / '.join(str(round(value(row))) for row in mine)   # noqa: E731
    table('(4) Milliseconds, each measurement (the load of the machine while it ran)', ('frame', 'what', 'ends in', 'whole', 'read', 'cell check', 'early check and check ahead', 'load %'),
          [(frame, what, counted(row['code'] for row in mine), show(mine, lambda row: row['wall_ms']), show(mine, lambda row: row['ms'].get('read', 0)), show(mine, lambda row: row['ms'].get('check', 0)),
            show(mine, lambda row: row['ms'].get('gate', 0) + row['ms'].get('gate_ahead', 0)), ' / '.join(str(row['busy']) for row in mine)) for (frame, what), mine in found.items()])


def tables(rows):
    """The tables of ROWS: each row says by its keys which pass wrote it."""
    failed = [row for row in rows if 'failed' in row]
    if failed:
        print(f'NOT asked, because the service did not take the request: {len(failed)}: ' + '; '.join(f'{row["name"]} ({row["failed"][:80]})' for row in failed))
    for show, key in ((table_frames, 'options'), (table_tried, 'start'), (table_saved, 'saved'), (table_times, 'what')):
        mine = [row for row in rows if key in row]
        if mine:
            show(mine)


# ---- the commands -------------------------------------------------------------------------------------------------------------------------
def rows_of(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.is_file() else []


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument('--copy', type=Path, metavar='DIR')
    what.add_argument('--list', type=Path, metavar='LIST')
    what.add_argument('--frames', type=Path, metavar='LIST')
    what.add_argument('--answers', type=Path, metavar='ROWS')
    what.add_argument('--saved', type=Path, metavar='ROWS')
    what.add_argument('--time', type=Path, metavar='ROWS')
    what.add_argument('--tables', type=Path, nargs='+', metavar='FILE')
    p.add_argument('--without', default='', metavar='ID', help='with --copy: the start of the ID of each saved answer that the copy does not have, joined by commas')
    p.add_argument('--store', type=Path, metavar='DIR')
    p.add_argument('--out', type=Path, metavar='FILE')
    p.add_argument('--only', default='', metavar='NAMES', help='only the frames whose name has one of these texts (joined by commas)')
    p.add_argument('--part', default='0/1', metavar='I/N')
    p.add_argument('--rounds', type=int, default=3)
    p.add_argument('--most', type=int, default=MOST, help='with --answers: the most answers in a row for one frame (a board can ask for 30 cells, one after the other)')
    p.add_argument('--seconds', type=float, default=float('inf'), help='take no new frame after this time; the same command again goes on there')
    a = p.parse_args(argv)
    for option, file in (('--list', a.list), ('--out', a.out)):   # review 165, L2: these two are files that the operator names
        if file and in_real_answers(file):
            raise ValueError(f'{option} names a file in the real answers of the user: give a file outside of them')
        if file and is_link(file):
            raise ValueError(f'{option} names a link, or a file with a second name: this tool writes into the file, so give a new one')
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if a.tables:
        tables([row for path in a.tables for row in rows_of(path)])
        return 0
    quiet()
    replay_session.use_main_folder_data()
    shots = replay_session.data_root()
    if a.copy:
        copy_store(a.copy, a.without)
        return 0
    if a.list:
        rows = listed(shots)
        a.list.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
        print(f'planning frames {len(rows)}, boards {boards(rows)}, by the tool that made them: {counted(r["kind"] for r in rows)}')
        return 0
    if not a.store or not a.out:
        p.error('--store and --out are necessary here')
    part, parts = map(int, a.part.split('/'))
    todo = [case for case in rows_of(a.frames or a.answers or a.saved or a.time) if any(text in case['name'] for text in a.only.split(','))]
    if a.answers:
        todo = [case for case in todo if asked(case)]
    if a.saved:
        todo = [dict(name=SHEET), *todo]
    done, clock = {(row.get('name'), row.get('chain')) for row in rows_of(a.out)}, clocks.Steady()
    end = clock.monotonic() + a.seconds

    def keep(row, line=''):
        with a.out.open('a', encoding='utf-8') as out:
            out.write(json.dumps(row, ensure_ascii=False) + '\n')
        if line:
            print(line, flush=True)
    with answers_from(a.store) as review, tempfile.TemporaryDirectory(prefix='editor-', dir=review.parent) as tmp:   # beside the copy: a run that is cut leaves nothing in the temp folder of the machine
        runs, pictures = Path(tmp) / 'runs', Path(tmp) / 'pictures'
        runs.mkdir(), pictures.mkdir()
        with Desk(shots, review, runs, clock=clocks.Steady() if a.time else None) as desk:
            answers = Answers(review, pictures) if a.answers or a.time else None
            chains = lambda case: [name for name in (CHAINS if a.answers else (None,)) if (case['name'], name) not in done]   # noqa: E731
            left = [case for case in todo[part::parts] if chains(case)]
            cut = False   # the time ran out between two answers for one frame
            for n, case in enumerate(left):
                if clock.monotonic() > end:
                    print(f'STOPPED by --seconds: {len(left) - n + cut} frames of this part are left')
                    break
                try:
                    if a.frames:
                        row = first(desk, case)
                        keep(row, f'{row["name"]} {row["code"]} {row["check"] or ""} {row["cells"] or ""} {(row.get("behind") or {}).get("code", "")}')
                    elif a.answers:
                        for row in tried(desk, answers, case, chains(case), a.most):
                            keep(row, f'{row["name"]} {row["start"]["check"]} {row["start"]["cells"]} {row["chain"]}: {[r["came"] for r in row.get("rounds", ())]}')
                            if clock.monotonic() > end:
                                cut = row['chain'] not in (None, chains(case)[-1])
                                break
                    elif a.saved:
                        found = list(saved(review)) if case['name'] == SHEET else in_force(shots, review, case)
                        keep(dict(name=case['name'], saved=found), f'{case["name"]} {counted(row["says"] for row in found)}' if found else '')
                    else:
                        for row in timed(desk, answers, case, a.rounds):
                            keep(row, f'{row["frame"]} round {row["round"]}: {row["what"]}: {row["code"]} {row["wall_ms"]} ms, load {row["busy"]} % {row.get("text", "")}')
                except ValueError as error:   # a request that the service does not take: the tables count these frames
                    keep(dict(name=case['name'], failed=str(error)[:300]), f'{case["name"]} FAILED: {error}')
            else:
                if cut:   # the last frame of the part
                    print('STOPPED by --seconds: 1 frame of this part is left')
    return 0


if __name__ == '__main__':
    sys.exit(main())
