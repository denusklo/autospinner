"""Work order 136: the table of what an answer from the phone would open (editor_table.py). Made-up recordings and a made-up answer store in a temporary folder; the service, the reader, the solver, the
cell check and the gate are the real ones. No recordings of the phone, no saved answer of the user, no device, no adb.

  Words       what a refusal says, read from texts that the tools themselves make here
  Recorded    which planning frames of a run folder count, and how often
  Copy        the copy of the saved answers: the real ones are refused under each name, also as the place of an output file, a copy with a link in it is refused, and no writer of the tools can reach
              the real ones. The main folder that git names is made up for the whole file (setUpModule), so the tests need no answers of the user on this machine
  Opened      an answer for the named cell and the plan again: which stops it opens, and which it does not. Since the merge of work orders 145 and 148 (round 2 of this order): the stand-in of the
              policy is at the place where the readers ask the policy, and the real mark guard decides after it (a clean rune of the user for this look, no flag of the reader)
  Learned     point 5 of the order: what a CONFIRMED answer changes for the cell check (turn.ordinary) of another board
  Saved       the saved answers of the user beside the reader
  Tables      the counts, and the one file that the time table changes
"""
import contextlib
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as tb  # noqa: E402  (the frames of the bridge tests)
import board_answers  # noqa: E402
import core  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import editor_table as et  # noqa: E402
import enhanced  # noqa: E402
import judge_policy  # noqa: E402
import judge_store  # noqa: E402
import known_states  # noqa: E402
import labelled  # noqa: E402
import mark_guard  # noqa: E402
import numpy as np  # noqa: E402
import replay_session  # noqa: E402
import review_queue  # noqa: E402
import special_cells  # noqa: E402
import state_kinds  # noqa: E402
import turn  # noqa: E402

NORMAL = review_queue.ORDINARY
LABELS = [turn.NAMES[letter] for letter in turn.PLAIN]   # of the gallery board tb.PLAIN


def cell_of(board, x, y):
    return board[90 * y:90 * y + 90, 90 * x:90 * x + 90]


def spotted(*cells, board=tb.PLAIN):
    """The gallery board with a white spot of 8x8 pixels in the corner of CELLS: too many pixels for the cell check, and nothing for the reader of the board."""
    out = board.copy()
    for x, y in cells:
        cell_of(out, x, y)[6:14, 6:14] = 255
    return out


def holding(fixture, source, x, y):
    """The gallery board with the cell SOURCE of the recorded board FIXTURE at X, Y."""
    out = tb.PLAIN.copy()
    cell_of(out, x, y)[:] = cell_of(cv2.imread(str(tb.FIX / fixture)), *source)
    return out


def picture(folder, name, board):
    """A frame with BOARD as the PNG that an item cites."""
    path = Path(folder) / f'{name}.png'
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), drag.raw_frame(tb.frame(board)))
    return path


def store(folder):
    """An answer store without an answer: FOLDER/review."""
    review = Path(folder) / 'review'
    for name in ('items', 'questions'):
        (review / name).mkdir(parents=True)
    review_queue.register(review, [])
    return review


def told_by_user(review, path, cell, base, state, handling=NORMAL, **ask):
    """A saved answer of the user, by the one writer of the tools. Returns its ID."""
    import ask_user
    _, (key,) = ask_user.ask(path.parent, [cell], image=path.name, review=review, reask=True, **ask)
    review_queue.human_label(review, key, dict(base=base, state=[state], handling=handling))
    return key


def seen_by_user(review, folder, looks, name='seen'):
    """The CLEAN runes of the user that the mark guard of work order 148 compares with: the user has answered `normal` for each of LOOKS ({(x, y): (colour, the 90x90 picture)}) on a capture of ANOTHER
    board (so no rule of the cell check takes the answer for the board of a test). One pixel of each picture differs by one level, as on any second capture: the same pixels would be the same input,
    and the store takes no provisional record for an input that the user has answered."""
    board = tb.other_board()
    for (x, y), (_, look) in looks.items():
        cell_of(board, x, y)[:] = look
        cell_of(board, x, y)[45, 45] ^= 1
    path = picture(folder, name, board)
    for (x, y), (base, _) in looks.items():
        told_by_user(review, path, f'{x},{y}', base, 'normal')


def no_guard():
    """The mark guard of work order 148 taken out in memory (both parts: the picture of the question and the live cell): what the same answers did before it."""
    stack = contextlib.ExitStack()
    stack.enter_context(patch.object(mark_guard, 'verdict', lambda review, record, clean_of, edge=None: (True, '')))
    stack.enter_context(patch.object(mark_guard, 'live', lambda cell, question, bottom=False, flagged=None, edge=None, **_: (True, '')))
    return stack


def main_of(folder, answers=True):
    """A made-up main folder of the project: a `.git`, and (ANSWERS) an answer store."""
    (Path(folder) / '.git').mkdir(parents=True, exist_ok=True)
    if answers:
        (Path(folder) / 'phone' / 'datasets' / 'review').mkdir(parents=True, exist_ok=True)
    return Path(folder)


def setUpModule():
    main = main_of(unittest.enterModuleContext(tempfile.TemporaryDirectory()))
    unittest.enterModuleContext(patch.object(replay_session, 'main_folder', lambda: main))


def spellings(folder):
    """Other names that the system takes for FOLDER, and that Path.resolve keeps: the four of review 165 (L1). Windows: `\\\\?\\` in front, and the share of the drive. The Mac: another case, and the data
    volume in front. Only the names that this machine knows."""
    folder = str(Path(folder).resolve())
    names = [f'\\\\?\\{folder}', f'\\\\localhost\\{folder[0]}${folder[2:]}'] if os.name == 'nt' else [folder.swapcase(), f'/System/Volumes/Data{folder}']
    return [Path(name) for name in names if os.path.isdir(name)]


def content(folder):
    return {p.relative_to(folder).as_posix(): sha256(p.read_bytes()).hexdigest() for p in Path(folder).rglob('*') if p.is_file()}


class Words(unittest.TestCase):
    def named(self, error):
        """The refusal that the service makes of the text of a tool."""
        refusal = core.named(str(error))
        self.assertIn(refusal.code, et.ASKED, refusal.text)
        return et.said(refusal.text, [LABELS[6 * y:6 * y + 6] for y in range(5)])

    def test_the_reader_flags_a_cell(self):
        for label in ('Water^', 'Dark+*', 'Badge?Heart/Fire', 'Hurricane', 'Fog?'):
            with self.assertRaises(turn.Stop) as caught:
                turn.parse_plan(0, f'[TOS] ABORT=unknown-or-special 3,0:{label}')
            self.assertEqual(self.named(caught.exception), ('reader', [('3,0', label)]))

    def test_the_gate_names_every_cell(self):
        with tempfile.TemporaryDirectory() as tmp:
            full = special_cells.upscale(drag.raw_frame(tb.frame()))
            with self.assertRaises(special_cells.Refused) as caught:
                special_cells.PreTouch(None, review=store(tmp))._require(full, [(1, 1, 'Water+'), (2, 3, 'Badge?Heart/Fire')])
        self.assertEqual(self.named(caught.exception), ('gate', [('1,1', 'Water+'), ('2,3', 'Badge?Heart/Fire')]))

    def test_a_state_without_an_answer(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'TOS_REVIEW': str(store(tmp))}), self.assertRaises(turn.Stop) as caught:
            turn.require_answered('iced', {(2, 2), (4, 1)})
        self.assertEqual(self.named(caught.exception), ('state iced', [('4,1', None), ('2,2', None)]))

    def test_another_refusal_names_no_rune(self):
        self.assertEqual(et.said('solver_refused:[TOS] NOT_FOUND'), ('other', []))
        self.assertIsNone(et.asked(dict(code='no_plan')))
        behind = dict(code='unknown_rune')
        self.assertIs(et.asked(dict(code='no_plan', behind=behind)), behind)

    def test_the_colours_and_the_look_of_a_label(self):
        self.assertEqual([et.colours_of(label) for label in ('Dark+', 'Badge?Heart/Fire', 'Hurricane', None)], [['dark'], ['heart', 'fire'], [], []])
        self.assertEqual([et.look_of(label) for label in ('Dark', 'Water^', 'Badge?Heart/Fire', 'Hurricane', '')], ['plain', 'X^', 'Badge?X/X', 'Hurricane', 'no label'])

    def test_what_came_of_an_answer(self):
        stop = dict(code='unknown_rune', check='cell check', cells=[('1,1', 'Water')])
        for then, wanted in ((dict(code='path'), 'path'), (dict(stop, cells=[('2,1', 'Fire')]), 'next cell'), (dict(stop), 'same cell'), (dict(stop, code='answer_missing', check='gate'), 'same cell, now by the gate'),
                             (dict(code='no_plan', planned=False), 'no_plan (before a plan)'), (dict(code='gate_refused', planned=True), 'gate_refused (after a plan)')):
            self.assertEqual(et.outcome(stop, then), wanted)
        self.assertEqual(et.outcome(stop, dict(stop, code='answer_missing', check='gate', cells=[('0,0', 'Water^')]), {'0,0', '1,1'}), 'same cell, now by the gate')   # a cell that was answered in an earlier round


class Recorded(unittest.TestCase):
    def test_the_planning_frames_of_the_run_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            shots = Path(tmp)

            def run(name, lines, **frames):
                folder = shots / name
                folder.mkdir(parents=True)
                (folder / 'actions.log').write_text(''.join(f'2026-12-01T10:00:00+08:00 | {line}\n' for line in lines), encoding='utf-8')
                for file, data in frames.items():
                    (folder / file.replace('__', '.').replace('_', '-')).write_bytes(data)
            typed = 'drag-gate-7.raw | {}.ref.raw | {}.log | animated=none | guard one drag from (0, 0), 3 moves'
            native = cv2.imencode('.png', cv2.resize(drag.raw_frame(tb.frame()), (1080, 2340)))[1].tobytes()
            run('run-a', ['w1 | guarded spin --first-combos=5+ | w1.log', 'w1 | guarded spin exit 1 | do not retry automatically', typed.format('w1', 'hand'), 'w2 | guarded spin --dry | w2.log', 'w3 | guarded spin --dry | w3.log',
                          'gone | guarded spin --dry | gone.log', 'drag-gate-8.raw | big.png | big.log | animated=none | guard one drag from (0, 0), 3 moves'],
                w1__ref__raw=tb.frame(), drag_gate_7__raw=tb.frame(), w2__ref__raw=tb.frame(), w3__ref__raw=tb.frame(tb.other_board()), big__png=native)
            run('run-b', [typed.format('x', 'early'), 'x | guarded spin --total-combos=7+ | x.log'], x__ref__raw=tb.frame())   # the person planned first, then the tool
            run('fake-c', ['w1 | guarded spin --dry | w1.log'], w1__ref__raw=tb.frame())
            run('bridge/session-1', ['t001 | guarded spin --combo-policy=auto | t001.log'], t001__ref__raw=tb.frame(spotted((2, 2))))   # a session of the service: the app sent the frame
            loop = shots / 'run-a' / 'turn-loop-1'
            picture(loop, 'turn-001', tb.PLAIN)
            (loop / 'turns.jsonl').write_text(json.dumps(dict(turn=1, image='turn-001.png', flags=['--beam=800'], reason='max_turns')) + '\n', encoding='utf-8')
            rows = {row['name']: row for row in et.listed(shots)}
        app = rows.pop('bridge/session-1/t001')
        self.assertEqual((app['kind'], app['options']), ('the app', ['--combo-policy=auto']))
        self.assertEqual(set(rows), {'run-a/w1', 'run-a/w2', 'run-a/w3', 'run-b/x', 'run-a/turn-loop-1/turn-001'})   # no fake phone, no native picture, no frame that was not kept
        self.assertEqual({name: row['board'] for name, row in rows.items()},
                         {'run-a/w1': 'run-a/w1', 'run-a/w2': 'run-a/w1', 'run-a/w3': 'run-a/w3', 'run-b/x': 'run-a/w1', 'run-a/turn-loop-1/turn-001': 'run-a/w1'})   # one board in three folders
        w1, x = rows['run-a/w1'], rows['run-b/x']
        self.assertEqual((w1['kind'], w1['options'], w1['live'], w1['also']), ('spin.sh', ['--first-combos=5+'], 'run-a/drag-gate-7.raw', ['run-a/hand']))
        self.assertEqual((x['kind'], x['options'], x['also']), ('spin.sh', ['--total-combos=7+'], ['run-b/early']))
        self.assertEqual((rows['run-a/turn-loop-1/turn-001']['kind'], rows['run-a/turn-loop-1/turn-001']['options']), ('turn.py', ['--beam=800']))


class Copy(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_the_real_answers_are_refused(self):
        real = sorted(review_queue.real_stores())
        self.assertGreaterEqual(len(real), 1)
        for review in real:
            for name in (review.parent, review, review / 'items', review.parent.parent):   # DIR of --store is the parent of `review`
                with self.subTest(name), self.assertRaisesRegex(ValueError, '--store'), et.answers_from(name):
                    self.fail('a real store was taken')
        with self.assertRaisesRegex(ValueError, 'no copy there'), et.answers_from(self.tmp):
            self.fail('an empty folder was taken')

    def checkout(self):
        """A made-up checkout stands for the real one, and review_queue.real_stores finds its store as it finds the real one. The main folder that --copy reads is made up too. No service starts
        (`self.desk` stands for it). A test that starts with this never names the real answers of the user. Returns the store."""
        real, main = store(self.tmp / 'home' / 'phone' / 'datasets'), store(main_of(self.tmp / 'main', answers=False) / 'phone' / 'datasets')
        for review in (real, main):
            (review.parent / 'labelled').mkdir()
            (review.parent / 'labelled' / 'labels.csv').write_text('sample\n', encoding='utf-8')
        self.rows, self.out = self.tmp / 'rows.jsonl', self.tmp / 'out.jsonl'
        self.rows.write_text(json.dumps(dict(name='a', file='a.raw', code='unknown_rune', cells=[['0,0', 'Fire']])) + '\n', encoding='utf-8')
        self.enterContext(patch.dict(os.environ))
        for owner, name in ((et, 'quiet'), (replay_session, 'use_main_folder_data')):   # they change this process: its priority, its environment
            self.enterContext(patch.object(owner, name))
        self.enterContext(patch.object(replay_session, 'main_folder', lambda: self.tmp / 'main'))
        self.enterContext(patch.object(review_queue, 'REPO', self.tmp / 'home'))
        self.assertEqual(review_queue.real_stores(), {real.resolve()})
        self.desk = self.enterContext(patch.object(et, 'Desk'))
        return real

    def there(self):
        """Every file with its bytes, and every folder."""
        return content(self.tmp), sorted(self.tmp.rglob('*'))

    def link(self, path, to):
        """A link at PATH to TO. Windows gives a symbolic link to an administrator only, and a junction (to a folder) to everybody. False: no link, this Windows gives none to a file."""
        try:
            os.symlink(to, path, target_is_directory=to.is_dir())
        except OSError:
            if not to.is_dir():
                return False
            import _winapi
            _winapi.CreateJunction(str(to), str(path))
        self.addCleanup(lambda: os.unlink(path))
        return True

    def refused(self, folder, words, commands=('--frames', '--answers', '--saved', '--time', '--copy')):
        """Each of COMMANDS with the store FOLDER: refused with WORDS, the service does not start, and not one file or folder is new, changed or gone."""
        before = self.there()
        for command in commands:
            with self.subTest(command, folder=str(folder)):
                typed = [command, str(folder)] if command == '--copy' else [command, str(self.rows), '--store', str(folder), '--out', str(self.out)]
                with self.assertRaisesRegex(ValueError, words):
                    et.main(typed)
                self.assertEqual(self.there(), before)
        self.desk.assert_not_called()

    def test_the_tool_refuses_the_real_answers_before_it_writes(self):
        """Work order 165: the reason why two source scans of work order 145 (phone/tools/test_judge_145_app.py and test_judge_145_r2.py) let this ONE file of the bridge ask board_answers and call a
        writer of the store: it works on a copy. Each command that takes a store, and --copy, with the folder of the real store, the store, a folder in it, a new folder in it, a folder whose `review` is
        a link to it, and the store that --copy reads (review 165, L3: a copy of the tree without its `.git` file knows that one through git only)."""
        real = self.checkout()
        linked = self.tmp / 'linked'
        linked.mkdir()
        self.link(linked / 'review', real)
        for folder in (real.parent, real, real / 'items', real / 'items' / 'new', linked, self.tmp / 'main' / 'phone' / 'datasets'):
            self.refused(folder, 'names the real answers of the user')
        copy = store(self.tmp / 'copy')   # the control: a copy is taken
        with et.answers_from(copy.parent) as review:
            self.assertEqual(review, copy.resolve())

    def test_another_spelling_of_the_real_answers_is_refused(self):
        """Review 165, L1: names say nothing, the system decides. First a name that differs on each system: the store of the list is known by a link, so no name of the folder is in the list."""
        real = self.checkout()
        self.link(self.tmp / 'alias', real.parent)
        with patch.object(review_queue, 'real_stores', lambda: {self.tmp / 'alias' / 'review'}):
            for folder in (real.parent, real / 'items' / 'new'):
                self.refused(folder, 'names the real answers of the user')
        names = spellings(real.parent)
        if os.name == 'nt' or sys.platform == 'darwin':
            self.assertGreaterEqual(len(names), 1)
        for folder in names:
            self.assertNotEqual((folder / 'review').resolve(), real.resolve())   # by its name it is another folder
            self.refused(folder, 'names the real answers of the user')

    def test_a_copy_with_a_link_in_it_is_refused(self):
        """Review 165, M1: a copy that a person made by hand, with a link at any place. It does not matter where the link leads."""
        real = self.checkout()
        (real / 'items' / 'one').mkdir()
        other = store(self.tmp / 'other')
        links = [('review/items', real / 'items'), ('review/questions', real / 'questions'), ('review/items/one', real / 'items' / 'one'), ('labelled', real.parent / 'labelled'),
                 ('review/items', other / 'items'), ('review', other), ('review/labels.csv', real / 'labels.csv')]
        for number, (name, to) in enumerate(links):
            copy = store(self.tmp / f'copy{number}').parent
            place = copy / name
            if place.is_dir():
                shutil.rmtree(place)
            place.unlink(missing_ok=True)
            if self.link(place, to):
                self.refused(copy, 'is a link, and this tool writes and deletes in a copy', ('--frames', '--answers', '--saved', '--time'))

    def test_what_a_link_in_a_copy_did(self):
        """The reason for the test above, with the look for links taken out: at the end of a run `clear` deletes in the real store the question that the user asked in that time, and through a linked sheet
        it takes back his answer."""
        real = self.checkout()
        copy = store(self.tmp / 'copy')
        shutil.rmtree(copy / 'items')
        self.link(copy / 'items', real / 'items')
        (copy / 'labels.csv').unlink()
        sheet = self.link(copy / 'labels.csv', real / 'labels.csv')
        if not sheet:
            shutil.copyfile(real / 'labels.csv', copy / 'labels.csv')
        looks = patch.object(et, 'links_in', lambda folder: iter(())), patch.object(et.Answers, 'still_a_copy', lambda self: None)   # the look at the start, and the one before each write
        with looks[0], looks[1], et.answers_from(copy.parent) as review:
            answers = et.Answers(review, self.tmp)
            (real / 'items' / 'asked-by-the-user').mkdir()
            with (real / 'labels.csv').open('a', encoding='utf-8') as labels:
                labels.write('answered-by-the-user\n')
            answers.clear()
        self.assertFalse((real / 'items' / 'asked-by-the-user').exists())
        self.assertEqual('answered-by-the-user' in (real / 'labels.csv').read_text(encoding='utf-8'), not sheet)
        with self.assertRaisesRegex(ValueError, 'is a link'), et.answers_from(copy.parent):
            self.fail('a copy with a link was taken')

    def test_a_file_with_a_second_name_is_a_link(self):
        """Review 165 round 2, L2: a hard link. Each use of an answer added a line to the real sheet, and `--list` made the real sheet empty. Every user can make one, on Windows too."""
        real = self.checkout()
        (real / 'items' / 'one').mkdir()
        (real / 'items' / 'one' / 'item.json').write_text('{}', encoding='utf-8')
        for number, name in enumerate(('review/labels.csv', 'review/provisional-use.jsonl', 'review/items/one/item.json', 'labelled/labels.csv')):
            copy, there = store(self.tmp / f'copy{number}').parent, real.parent / name
            there.touch()
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            (copy / name).unlink(missing_ok=True)
            os.link(there, copy / name)
            self.refused(copy, 'is a link, and this tool writes and deletes in a copy', ('--frames', '--answers', '--saved', '--time'))
        copy, second = store(self.tmp / 'copy').parent, self.tmp / 'second.jsonl'
        os.link(real / 'labels.csv', second)
        before = self.there()
        for typed in (['--list', str(second)], ['--answers', str(self.rows), '--store', str(copy), '--out', str(second)]):
            with self.subTest(typed[0]), self.assertRaisesRegex(ValueError, f'{typed[0] if typed[0] == "--list" else "--out"} names a link, or a file with a second name'):
                et.main(typed)
            self.assertEqual(self.there(), before)
        self.desk.assert_not_called()

    def test_a_tree_that_git_does_not_know_refuses_each_command(self):
        """Review 165 round 2, L1: a copy of the source tree in no Git folder, and one in the folder of another project. There the tool did not know the real answers, and took them as --store."""
        real = self.checkout()
        for name, main in (('no Git folder', self.tmp / 'exported'), ('another project', main_of(self.tmp / 'other-project', answers=False))):
            main.mkdir(exist_ok=True)
            with self.subTest(name), patch.object(replay_session, 'main_folder', lambda: main), patch.object(review_queue, 'real_stores', lambda: {main / 'phone' / 'datasets' / 'review'}):
                for folder in (real.parent, self.tmp / 'new'):
                    self.refused(folder, 'git does not name the main folder of this project here')
                with self.assertRaisesRegex(ValueError, 'git does not name the main folder of this project here'):
                    et.main(['--list', str(self.out)])
        self.assertFalse(self.out.exists())

    def test_a_link_that_comes_during_a_run_ends_it(self):
        """Review 165 round 2, L3: the look at the start did not see it, and the clean-up deleted in the real store what the user asked in that time. The run ends: it does not go on with the next frame."""
        real = self.checkout()
        copy = store(self.tmp / 'copy')
        (real / 'items' / 'asked-by-the-user').mkdir()
        before = content(real), sorted(real.rglob('*'))

        def tried(desk, answers, case, chains, most):
            shutil.rmtree(copy / 'items')
            self.link(copy / 'items', real / 'items')
            for act in (answers.clear, lambda: answers.give(picture(self.tmp / 'run', 'asked', tb.PLAIN), '2,2', 'water', 'normal')):
                with self.assertRaisesRegex(RuntimeError, 'is a link now'):
                    act()
            answers.clear()
        with patch.object(et, 'tried', tried), self.assertRaisesRegex(RuntimeError, 'items is a link now: nothing was written or deleted there'):
            et.main(['--answers', str(self.rows), '--store', str(copy.parent), '--out', str(self.out)])
        self.assertEqual((content(real), sorted(real.rglob('*'))), before)
        self.assertFalse(self.out.exists())

    def test_a_run_that_the_time_cuts_says_so_and_leaves_nothing_in_the_temp_folder(self):
        """Review 136 round 2, N2: when --seconds ran out between two answers for the LAST frame, nothing said so, and a loop script took the part for complete. The same command again completes it."""
        self.checkout()
        copy = store(self.tmp / 'copy').parent
        frame = dict(name='a', file='a.raw', code='unknown_rune', cells=[['0,0', 'Fire']], text='', check='cell check')
        self.rows.write_text(''.join(json.dumps(dict(frame, name=name)) + '\n' for name in 'ab'), encoding='utf-8')
        now = [0.0]

        def tried(desk, answers, case, chains, most):
            for name in chains:
                now[0] += 1
                yield dict(name=case['name'], board=case['name'], first='unknown_rune', start=frame, chain=name, rounds=[dict(came='same cell', answers=[dict(cell='0,0', refused='', today='')], doors=[], then={})])
        clock = type('Clock', (), dict(monotonic=lambda self: now[0]))
        command = ['--answers', str(self.rows), '--store', str(copy), '--out', str(self.out), '--seconds']

        def run(seconds):
            said = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
            with patch.object(et, 'tried', tried), patch.object(et.clocks, 'Steady', clock), contextlib.redirect_stdout(said):
                et.main([*command, str(seconds)])
            said.seek(0)
            with contextlib.redirect_stdout(io.StringIO()) as tables:
                et.tables(et.rows_of(self.out))
            return [line for line in said.read().splitlines() if 'STOPPED' in line], 'NOT complete: 1 frames' in tables.getvalue()
        self.assertEqual(run(1.5), (['STOPPED by --seconds: 2 frames of this part are left'], True))     # two of the four answers for the first frame
        self.assertEqual(run(3.5), (['STOPPED by --seconds: 1 frame of this part is left'], True))       # the first frame is complete, two answers for the last one
        self.assertEqual(run(1.5), ([], False))                                                          # the time is over after the last answer: the part is complete
        runs = self.desk.call_args[0][2]
        self.assertEqual((runs.parent.parent, runs.parent.name[:7], sorted(p.name for p in copy.iterdir())), (copy.resolve(), 'editor-', ['review']))   # R1, L7: beside the copy, and gone

    def test_no_command_puts_its_rows_into_the_real_answers(self):
        """Review 165, L2: --list and --out are files that the operator names. `--list` made the sheet of the answers empty, and `--out` put foreign lines into the store."""
        real = self.checkout()
        copy = store(self.tmp / 'copy').parent
        self.enterContext(patch.object(et, 'listed', lambda shots: []))
        before = self.there()
        files = [real / 'labels.csv', real / judge_store.STORE, real / 'items' / 'new.jsonl', real.parent / 'labelled' / 'labels.csv', *(folder / 'review' / 'labels.csv' for folder in spellings(real.parent))]
        for file in files:
            for typed in (['--list', str(file)], *([command, str(self.rows), '--store', str(copy), '--out', str(file)] for command in ('--frames', '--answers', '--saved', '--time'))):
                with self.subTest(typed[0], file=str(file)):
                    with self.assertRaisesRegex(ValueError, f'{"--list" if typed[0] == "--list" else "--out"} names a file in the real answers of the user'):
                        et.main(typed)
                    self.assertEqual(self.there(), before)
        self.desk.assert_not_called()
        with patch('builtins.print'):   # the control: a file at another place is written
            et.main(['--list', str(self.out)])
        self.assertEqual(self.out.read_text(encoding='utf-8'), '')

    def test_no_writer_of_the_tools_reaches_the_real_answers(self):
        review, before = store(self.tmp), known_states.REVIEW
        with patch.dict(os.environ):
            os.environ.pop(review_queue.SANDBOX_ENV, None)
            with et.answers_from(self.tmp) as copy:
                self.assertEqual((copy, known_states.REVIEW, board_answers.review_dir()), (review.resolve(),) * 3)
                for real in review_queue.real_stores():
                    with self.assertRaises(review_queue.SandboxRefused):
                        review_queue.store(real)
                    with self.assertRaises(review_queue.SandboxRefused):
                        review_queue.guard_data(real.parent / 'labelled')
                self.assertEqual(review_queue.store(copy), copy)
            self.assertNotIn(review_queue.SANDBOX_ENV, os.environ)
        self.assertEqual(known_states.REVIEW, before)

    def test_a_copy_that_a_stopped_run_left_open_is_refused(self):
        review = store(self.tmp)
        before = content(self.tmp)
        path = picture(self.tmp / 'run', 'asked', tb.PLAIN)
        answers = et.Answers(review, path.parent)
        self.assertEqual(answers.give(path, '2,2', 'water', 'normal'), dict(refused='', today=''))
        with self.assertRaisesRegex(ValueError, 'was stopped'), et.answers_from(self.tmp):
            self.fail('a copy with the answers of another run was taken')
        answers.clear()
        path.unlink()
        self.assertEqual(content(self.tmp), before)
        with et.answers_from(self.tmp):
            pass

    def test_a_copy_with_and_without_one_answer(self):
        main = main_of(self.tmp / 'main', answers=False)
        review, portable = store(main / 'phone' / 'datasets'), main / 'phone' / 'datasets' / 'labelled'
        path = picture(self.tmp / 'run', 'old', tb.PLAIN)
        keys = {}
        for cell, base, handling in (('5,0', 'fire', 'unknown'), ('2,0', 'water', NORMAL)):
            keys[base] = told_by_user(review, path, cell, base, 'enhanced', handling)
            row = review_queue.sheet(review)[keys[base]]
            labelled.publish_crop(portable, review_queue.item(review, keys[base]), review / 'items' / keys[base] / 'crop.png', base=base, state='enhanced', handling=handling, name='', source=labelled.RUNE_PAGE, when=row['time'])
        before = content(main / 'phone' / 'datasets')
        with patch.object(replay_session, 'main_folder', lambda: main):
            et.copy_store(self.tmp / 'whole')
            et.copy_store(self.tmp / 'less', keys['fire'][:12])
            et.copy_store(self.tmp / 'none', f'{keys["fire"][:12]},{keys["water"]}')
            with self.assertRaises(FileExistsError):
                et.copy_store(self.tmp / 'whole')
        for folder in (main / 'phone' / 'datasets', self.tmp / 'whole'):   # the originals were only read
            self.assertEqual(content(folder), before)
        self.assertIn('different handling', known_states.KnownStates(self.tmp / 'whole' / 'review').kind_handling('enhanced')[1])
        less = known_states.KnownStates(self.tmp / 'less' / 'review')
        self.assertEqual((less.kind_handling('enhanced'), less.skipped), ((NORMAL, ''), []))
        self.assertEqual(known_states.KnownStates(self.tmp / 'none' / 'review').kind_handling('enhanced')[1], 'no user answer for the state enhanced')


class Opened(unittest.TestCase):
    """One service for the class. The enhanced rune of a recorded board stands for a glow that the tools cannot name: the picture test that names it (enhanced.resolve) says nothing here.
    The store of the class holds two answers of the user: he has seen the spotted Water and the spotted Dark of these boards on another board and called them normal runes (SEEN). Without them the mark
    guard refuses each record (test_the_mark_guard_decides_after_the_stand_in)."""
    SEEN = {(2, 2): 'water', (4, 3): 'dark'}
    BOARDS = dict(spot=lambda: spotted((2, 2)), two=lambda: spotted((2, 2), (4, 3)), glow=lambda: holding('run8-c2-board.png', (3, 0), 3, 0), thorn=lambda: holding('kinds-62/w8-board.png', (0, 0), 0, 0))

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.shots, runs = cls.tmp / 'shots', cls.tmp / 'runs'
        runs.mkdir()
        (cls.shots / 'run').mkdir(parents=True)
        for name, board in cls.BOARDS.items():
            (cls.shots / 'run' / f'{name}.ref.raw').write_bytes(tb.frame(board()))
        (cls.shots / 'run' / 'live.raw').write_bytes(tb.frame(spotted((2, 2))))
        seen_by_user(store(cls.tmp), cls.tmp / 'seen', {cell: (base, cell_of(spotted(cell), *cell)) for cell, base in cls.SEEN.items()})
        cls.enterClassContext(patch.object(enhanced, 'resolve', lambda *_, **__: {}))
        cls.review = cls.enterClassContext(et.answers_from(cls.tmp))
        cls.desk = cls.enterClassContext(et.Desk(cls.shots, cls.review, runs, states=3000))   # any path is enough here
        cls.answers = et.Answers(cls.review, cls.tmp / 'shots' / 'run')

    def case(self, name, live=None):
        return dict(name=f'run/{name}', file=f'run/{name}.ref.raw', kind='spin.sh', options=['--first-combos=3+'], then='refused', live=live, board=f'run/{name}')

    def start(self, name):
        start = self.desk.ask(self.case(name))
        self.assertIn(start['code'], et.ASKED, start)
        return start

    def chain(self, name, start, state, answers=None, colour=lambda label: (et.colours_of(label) or et.COLOURS)[0], most=et.MOST):
        """The rounds of answers after START, the stop of the frame NAME (the last frame that was asked)."""
        return et.chain(self.desk, answers or self.answers, et.pixels(self.shots / 'run' / f'{name}.ref.raw'), start, colour, state, most=most)

    def test_a_rune_that_the_cell_check_does_not_know(self):
        """The whole row of the table: the answer `normal` opens the stop, with the colour of the reader only; the check before the touch passes on another capture; and the copy is as it was.
        The answer `enhanced` opened it too before work order 148. Now the mark guard wants a clean ENHANCED rune of the user that looks like the cell, and a plain rune never looks like one."""
        before = content(self.review)
        case = et.first(self.desk, self.case('spot', live='run/live.raw'))
        self.assertEqual((case['code'], case['check'], case['cells'], case['planned'], case['flagged'], case['flags']), ('unknown_rune', 'cell check', [('2,2', 'Water')], True, [], {'--first-combos': '3+'}), case)
        rows = list(et.tried(self.desk, self.answers, case, ('normal', 'enhanced', 'wrong normal')))
        row = {one['chain']: one['rounds'] for one in rows}
        self.assertEqual((list(row), {one['first'] for one in rows}), (['normal', 'enhanced', 'wrong normal'], {'unknown_rune'}))
        for state in ('normal', 'enhanced'):
            self.assertEqual([(one['cell'], one['colour'], one['refused']) for one in row[state][0]['answers']], [('2,2', 'water', '')])
        self.assertEqual([r['came'] for r in row['normal']], ['path'], row['normal'])
        self.assertEqual(row['normal'][0]['doors'], ['it names Water/normal for cell 2,2'])   # rule b of the cell check, and nothing else
        self.assertEqual(row['normal'][0]['then']['by_answer'], dict(solver=[], check=['2,2'], gate=[]))
        self.assertEqual((row['normal'][0]['then']['confirm']['code'], row['normal'][0]['then']['confirm']['live']), ('go', 'the recorded live capture'))
        self.assertEqual(([r['came'] for r in row['enhanced']], row['enhanced'][0]['doors']), (['same cell'], []), row['enhanced'])
        self.assertIn('2,2: a provisional answer was refused: mark guard: the user has confirmed no clean enhanced water rune', row['enhanced'][0]['then']['text'])
        self.assertEqual([(r['came'], r['answers'][0]['colour']) for r in row['wrong normal']], [('same cell', 'fire')])   # rule b compares the colour
        self.assertEqual(row['normal'][0]['answers'][0]['today'], '')   # the policy of today counts it: normal, and the colour that the reader sees
        self.assertIn('enhanced is not in the list of states', row['enhanced'][0]['answers'][0]['today'])
        self.assertEqual(content(self.review), before)

    def test_before_the_mark_guard_either_answer_opened_the_cell(self):
        """The twin of the test above: with the guard taken out in memory the answer `enhanced` opens the same cell. So the refusal above is the guard's, and the stand-in lets both states count."""
        start = self.start('spot')
        with no_guard():
            for state in ('normal', 'enhanced'):
                rounds = self.chain('spot', start, state)
                self.assertEqual(([r['came'] for r in rounds], rounds[0]['doors']), (['path'], [f'it names Water/{state} for cell 2,2']), rounds)

    def test_the_mark_guard_decides_after_the_stand_in(self):
        """Work order 148: the stand-in of the policy lets the record count, and the cell stays closed when the user has no clean rune that looks like it: no Water at all, or the Water of this very
        cell without the spot (so the spot alone is the reason). With the spotted Water (the store of the class) the same answer opens the cell: the test above."""
        for name, look, why in (('nothing', None, 'mark guard: the user has confirmed no clean normal water rune'), ('no spot', cell_of(tb.PLAIN, 2, 2), 'mark guard: the picture is not a clean normal water rune: ')):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                review = store(tmp)
                if look is not None:
                    seen_by_user(review, Path(tmp) / 'seen', {(2, 2): ('water', look)})
                with et.answers_from(tmp) as review:
                    rounds = self.chain('spot', self.start('spot'), 'normal', et.Answers(review, Path(tmp)))
                self.assertEqual(([r['came'] for r in rounds], rounds[0]['answers'][0]['refused'], rounds[0]['doors']), (['same cell'], '', []), rounds)
                self.assertIn(f'unknown_or_special_cell:2,2: a provisional answer was refused: {why}', rounds[0]['then']['text'])
                if look is not None:
                    self.assertRegex(rounds[0]['then']['text'], r'a patch of (4[1-9]|[5-9]\d)\b')   # the white spot of 8x8 pixels: over the limit of 40

    def test_the_stand_in_is_where_the_readers_ask_the_policy(self):
        """Round 2 of the order. The policy of today lets no record `enhanced` count on a phone. The readers of the answers take their list from judge_store.usable: the record is in it only inside
        `count`. A stand-in at judge_store.decide, where it was before work order 145, changes nothing for them. And the stand-in itself takes only what the app can say."""
        with tempfile.TemporaryDirectory() as tmp:
            store(tmp)
            path = picture(Path(tmp) / 'run', 'asked', tb.PLAIN)
            with et.answers_from(tmp) as review:
                answers, policy = et.Answers(review, path.parent), judge_policy.load()
                read = lambda: [(record['base'], record['states']) for record, _ in judge_store.usable(review, policy, 'phone')]   # noqa: E731
                self.assertIs(answers.decide, judge_store.base_decide)   # the key `today`: the real policy
                with answers.count():
                    self.assertEqual(answers.give(path, '2,2', 'water', 'enhanced')['refused'], '')
                    self.assertEqual(read(), [('water', ['enhanced'])])
                    key, = judge_store.load(review)
                    record = judge_store.load(review)[key]
                    with patch.object(judge_store, et.POLICY, answers.decide):
                        self.assertEqual(read(), [])
                        with patch.object(judge_store, 'decide', et.app_rule):
                            self.assertEqual(read(), [])
                    for other in (dict(states=['locked']), dict(states=['enhanced', 'race_mark']), dict(states=[]), dict(handling='must clear'), dict(base='unknown'), dict(base='heal')):
                        self.assertEqual(et.app_rule(review, dict(record, **other), policy, 'phone'), (False, 'not an answer that the app can give'), other)
                    self.assertEqual(et.app_rule(review, record, policy, 'phone'), (True, ''))
                self.assertEqual(judge_store.load(review), {})   # `count` puts the copy back

    def test_the_recorded_options_that_the_app_can_set(self):
        left = self.desk.start(dict(options=['--team=1-28', '--use-team-ignores', '--first-combos=5+', '--beam=800', '--dry']))
        session = self.desk.session
        self.assertEqual((session.team, session.ignores, session.flags, left), ('1-28', True, {'--first-combos': '5+'}, ['--dry']))
        left = self.desk.start(dict(options=['--team=no-such-team', '--first-combos=5+']))   # the service does not take the team: the frame is asked without it, and the row says so
        self.assertEqual((self.desk.session.team, self.desk.session.flags, left[0]), (None, {'--first-combos': '5+'}, 'team=no-such-team'))
        self.assertFalse(session.folder.exists())   # 2 MB for each plan
        self.desk.start(dict(options=['--first-combos=5+']), rules=False)
        self.assertEqual(self.desk.session.flags, {'--shield-rule': 'keep_one'})
        self.assertEqual(self.desk.ask(self.case('thorn'), rules=False)['flags'], {'--shield-rule': 'keep_one'})   # review 136, L1: the row says the rule that this script has set

    def test_the_next_cell(self):
        start = self.start('two')
        rounds = self.chain('two', start, 'normal')
        self.assertEqual(start['cells'], [('2,2', 'Water')])
        self.assertEqual([(r['came'], [one['cell'] for one in r['answers']]) for r in rounds], [('next cell', ['2,2']), ('path', ['4,3'])])
        self.assertEqual([r['came'] for r in self.chain('two', start, 'normal', most=1)], ['next cell'])   # --most: a board can ask for 30 cells

    def test_a_glow_stays_closed_for_an_answer_since_the_mark_guard(self):
        """The reader flags the glow (`Water^`). The mark guard of work order 148 refuses the answer two times over: the user has no clean enhanced Water that looks like it, and the reader flags the
        cell on the frame of the question. So no answer opens this stop of the reader now. The twin below has what the answer did before the guard."""
        start = self.start('glow')
        self.assertEqual((start['check'], start['cells'], start['planned']), ('reader', [('3,0', 'Water^')], False))
        for state in ('normal', 'enhanced'):
            rounds = self.chain('glow', start, state)
            self.assertEqual(([r['came'] for r in rounds], rounds[0]['answers'][0]['refused'], rounds[0]['doors']), (['same cell'], '', []), rounds)
        with self.answers.count():   # the two reasons, from the guard itself, for the record that the chain makes
            self.assertEqual(self.answers.give(self.answers.picture(et.pixels(self.shots / 'run' / 'glow.ref.raw')), '3,0', 'water', 'enhanced')['refused'], '')
            record, = judge_store.load(self.review).values()
            self.assertEqual(mark_guard.verdict(self.review, record, mark_guard.Clean(self.review)), (False, 'mark guard: the user has confirmed no clean enhanced water rune, so there is nothing to compare the picture with'))
            with patch.object(mark_guard, 'judge', lambda *_, **__: (True, '')):   # the pixels pass: the reader is the second witness
                self.assertEqual(mark_guard.verdict(self.review, record, lambda state: []),
                                 (False, 'mark guard: the reader flags the cell on the frame of the question (Water^); a provisional answer never stands in for the reader'))

    def test_before_the_mark_guard_a_glow_needed_the_answer_enhanced_and_the_gate_read_the_record_too(self):
        """The twin: the guard taken out in memory. This is the row of the table as it was before the merge of work order 148."""
        start = self.start('glow')
        with no_guard():
            self.assertEqual([r['came'] for r in self.chain('glow', start, 'normal')], ['same cell'])
            rounds = self.chain('glow', start, 'enhanced')
            self.assertEqual([r['came'] for r in rounds], ['path'], rounds)
            self.assertEqual(rounds[0]['doors'], ['it covers an unknown or special cell', 'it names Water/enhanced for cell 3,0'])   # two rules: rule b, and KnownStates.covered in the gate
            self.assertEqual(rounds[0]['then']['by_answer'], dict(solver=['3,0'], check=['3,0'], gate=['3,0']))
            rounds = self.chain('glow', start, 'enhanced', colour=lambda _label: 'heart')   # the reader said Water: rule b takes any colour for a glow, and the solver plays it
            self.assertEqual([r['came'] for r in rounds], ['path'], rounds)
            self.assertEqual(rounds[0]['then']['letters'][0][3], 'h')

    def test_one_old_answer_with_another_handling_closes_the_gate_for_every_enhanced_record(self):
        """The saved answers of the user have such a row (fire, enhanced, handling unknown): KnownStates then drops each provisional record with the state enhanced, whatever its colour.
        The mark guard is taken out in memory: with it the answer for a glow does not come as far as this rule (the test of the glow above)."""
        with tempfile.TemporaryDirectory() as tmp:
            told_by_user(store(tmp), picture(tmp, 'old', tb.PLAIN), '5,0', 'fire', 'enhanced', 'unknown')
            with et.answers_from(tmp) as review, no_guard():
                rounds = self.chain('glow', self.start('glow'), 'enhanced', et.Answers(review, Path(tmp)))
        self.assertEqual([r['came'] for r in rounds], ['same cell, now by the gate'], rounds)
        self.assertEqual((rounds[0]['then']['code'], rounds[0]['then']['planned']), ('answer_missing', True))

    def test_a_record_that_the_store_does_not_take(self):
        """The answer of the user wins for its own rune. But an old answer on a board of 30 iced runes closes its place on EVERY board: no cell of that frame can be compared (judge_store.same_rune)."""
        ice = np.tile(state_kinds.small(cv2.imread(str(state_kinds.FIXTURES / 'iced-heart.png'))), (5, 6, 1))
        for board, base, state, handling, why in ((spotted((2, 2)), 'water', 'locked', NORMAL, 'the user has answered this rune'), (ice, 'heart', 'iced', 'must clear', et.CLOSED)):
            with self.subTest(why), tempfile.TemporaryDirectory() as tmp:
                told_by_user(store(tmp), picture(tmp, 'old', board), '2,2', base, state, handling)
                with et.answers_from(tmp) as review:
                    rounds = self.chain('spot', self.start('spot'), 'normal', et.Answers(review, Path(tmp)))
                self.assertEqual([r['came'] for r in rounds], [f'no record: {why}'], rounds)

    def test_another_mark_stays_closed(self):
        start = self.start('thorn')
        self.assertEqual((start['check'], start['cells'][0][0]), ('reader', '0,0'))
        self.assertRegex(start['cells'][0][1], r'\*$')
        for state in ('normal', 'enhanced'):
            self.assertEqual([r['came'] for r in self.chain('thorn', start, state)], ['same cell'])


class Learned(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.review = store(self.tmp)
        self.enterContext(patch.dict(os.environ, {'TOS_REVIEW': str(self.review)}))
        self.enterContext(patch.object(known_states, 'REVIEW', self.review))
        self.path = picture(self.tmp / 'run', 'asked', spotted((2, 2)))

    def test_the_examples_of_the_cell_check_are_files_of_the_repository(self):
        opened, real = [], turn.screen.read_frame
        nobody = patch.object(known_states, 'KnownStates', side_effect=AssertionError), patch.object(board_answers, 'recent', side_effect=AssertionError), patch.object(review_queue, 'sheet', side_effect=AssertionError)
        with patch.object(turn.screen, 'read_frame', lambda path: opened.append(Path(path)) or real(path)), nobody[0], nobody[1], nobody[2]:
            self.assertEqual(len(turn.atlas()), 97)
        self.assertEqual({path.parent for path in opened}, {turn.HERE / 'fixtures'})

    def test_a_confirmed_answer_counts_for_its_own_board_only(self):
        asked, other = spotted((2, 2)), tb.other_board(2)
        cell_of(other, 2, 2)[:] = cell_of(asked, 2, 2)   # another board that shows the same picture of the rune at the same place
        labels = [LABELS[(i - 12) % 30] if i != 14 else 'Water' for i in range(30)]
        with self.assertRaisesRegex(turn.Stop, '^unknown_or_special_cell:2,2$'):
            turn.ordinary(asked, LABELS, turn.atlas(), review=self.review)
        told_by_user(self.review, self.path, '2,2', 'water', 'normal')
        self.assertRegex(' '.join(turn.ordinary(asked, LABELS, turn.atlas(), review=self.review)), r'cell 2,2 Water: accepted by rule b \(user answered Water/normal')
        with self.assertRaisesRegex(turn.Stop, '^unknown_or_special_cell:2,2$'):
            turn.ordinary(other, labels, turn.atlas(), review=self.review)

    def test_only_a_confirmed_enhanced_rune_is_an_example_of_rule_c(self):
        """Rule c (enhanced.resolve) gets the crops of the user's answers with the state enhanced. A provisional record is none of them, and the state normal never is one."""
        given, frame = [], drag.raw_frame(tb.frame(spotted((2, 2))))
        answers = et.Answers(self.review, self.path.parent)

        def examples():
            with patch.object(enhanced, 'resolve', lambda *_, exemplars, **__: given.append([base for base, _ in exemplars()]) or {}):
                turn.enhanced_letters(frame, [(2, 2)])
            return given[-1]
        self.assertEqual(answers.give(self.path, '2,2', 'water', 'enhanced')['refused'], '')
        self.assertEqual(examples(), [])
        key, = judge_store.load(self.review)
        review_queue.human_label(self.review, key, dict(base='water', state=['enhanced'], handling=NORMAL))   # what `correct` on the PC writes (pane_answer.confirm -> save)
        self.assertEqual(judge_store.load(self.review)[key]['status'], 'confirmed')
        self.assertEqual(examples(), ['water'])
        review_queue.human_label(self.review, key, dict(base='water', state=['normal'], handling=NORMAL))
        self.assertEqual(examples(), [])


class Saved(unittest.TestCase):
    def test_the_answers_of_the_user_beside_the_reader(self):
        """The sheet: the newest answer for a cell, on the frame of the question, and a picture that changed is not read. The planning frames: another capture of a board that has an answer."""
        with tempfile.TemporaryDirectory() as tmp:
            shots, review = Path(tmp), store(tmp)
            path, gone = picture(shots / 'run', 'asked', holding('kinds-62/w8-board.png', (0, 0), 0, 0)), picture(shots / 'run', 'gone', tb.PLAIN)
            for cell, base, state in (('2,2', 'water', 'normal'), ('3,2', 'light', 'normal'), ('0,0', 'light', 'normal')):   # right; the rune is Fire; a thorn on a Heart
                told_by_user(review, path, cell, base, state)
            told_by_user(review, gone, '1,1', 'wood', 'normal')
            told_by_user(review, path, '3,2', 'light', 'normal', deferred=True)   # the same cell in a second question: the newest answer counts
            told_by_user(review, path, '3,2', 'light', 'normal')
            told_by_user(review, path, '2,2', 'fire', 'normal', deferred=True)
            told_by_user(review, path, '2,2', 'water', 'normal')
            gone.write_bytes(path.read_bytes())
            rows = {(row['frame'], row['cell']): row for row in et.saved(review)}
            (shots / 'run' / 'again.raw').write_bytes(tb.frame(holding('kinds-62/w8-board.png', (0, 0), 0, 0)))
            (shots / 'run' / 'other.raw').write_bytes(tb.frame(tb.other_board()))
            force = {name: et.in_force(shots, review, dict(name=name, file=f'run/{name}.raw', board='b')) for name in ('again', 'other')}
        said = {cell: (row['says'], row.get('reader'), row.get('sure')) for (_, cell), row in rows.items()}
        self.assertEqual(said, {'2,2': ('same', 'Water', True), '3,2': ('other colour', 'Fire', True), '0,0': ('other colour', 'Heart*', False), '1,1': ('not read', None, None)})
        self.assertEqual({row['cell']: (row['says'], row['sure']) for row in force['again']}, {'2,2': ('same', True), '3,2': ('other colour', True), '0,0': ('other colour', False)})
        self.assertEqual(force['other'], [])


class Tables(unittest.TestCase):
    def printed(self, rows):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            et.tables(rows)
        return out.getvalue()

    def test_the_counts(self):
        nothing = dict(solver=[], check=[], gate=[])
        stop = dict(code='unknown_rune', text='unknown_or_special_cell:1,1', check='cell check', cells=[['1,1', 'Water']])
        frame = lambda name, board, **row: dict(dict(name=name, board=board, options=[], by_answer=nothing, behind=None), **row)   # noqa: E731
        rows = [frame('a', 'a', code='path'), frame('b', 'b', code='path', by_answer=dict(nothing, check=['1,1'])), frame('c', 'c', flagged=[], **stop), frame('d', 'c', flagged=[['0,0', 'Fire#']], **stop),
                frame('e', 'e', code='no_plan', behind=dict(stop)), dict(name='f', failed='400 no')]
        text = self.printed(rows)
        self.assertIn('| path | 2 | 2 | - |', text)
        self.assertIn('| no_plan | 1 | 1 | unknown_rune 1 |', text)
        self.assertIn('| unknown_rune | cell check | plain | 3 | 2 | 1 3 | 0, 1 |', text)
        self.assertIn('for a cell of that very board: 1 frames (1 boards): solver 0, check 1, gate 0', text)
        self.assertIn('did not take the request: 1: f (400 no)', text)

    def test_the_outcomes(self):
        start = dict(code='unknown_rune', text='', check='reader', cells=[['1,1', 'Water^']])
        one = lambda came, **then: [dict(came=came, answers=[dict(cell='1,1', refused='', today='')], doors=['it names Water/enhanced for cell 1,1'], then=then)]   # noqa: E731
        go = dict(confirm=dict(code='go', live='the recorded live capture'))
        rounds = {'normal': one('same cell'), 'enhanced': one('path', **go), 'wrong normal': one('same cell'), 'wrong enhanced': one('path')}
        text = self.printed([*(dict(name='a', board='a', start=start, chain=name, rounds=r) for name, r in rounds.items()), dict(name='b', start=start, chain=None)])
        self.assertIn('| reader | X^ | 1 (1) | normal | same cell 1 | same cell 1 | - | - | same cell 1 |', text)
        self.assertIn('| reader | X^ | 1 (1) | enhanced | path 1 | path 1 | 1 1 | go on the recorded live capture 1 | path 1 |', text)
        self.assertIn('| enhanced | it names ../enhanced .. | 1 |', text)
        self.assertIn("NOT the stop of (1) when it was asked again: ['b']", text)
        self.assertNotIn('NOT complete', text)
        self.assertIn('NOT decided with this store: 0 frames', text)

    def test_what_the_outcomes_do_not_show(self):
        """Review 136, L1 and L4: a frame that stops on something else first, and a frame that this store cannot decide (no path, and no "never")."""
        start = dict(code='unknown_rune', text='', check='cell check', cells=[['1,1', 'Water']])
        rows = [dict(name=name, board=name, first=first, start=start, chain=chain, rounds=[dict(came=came, answers=[], doors=[], then=dict(confirm=dict(code='go', live='x')))])
                for name, first, came in (('a', 'no_plan', 'path'), ('b', 'unknown_rune', 'same cell'), ('c', 'shield_decision', f'no record: {et.CLOSED}'), ('d', 'unknown_rune', 'next cell')) for chain in et.CHAINS]
        text = self.printed(rows)
        self.assertIn('ends with the recorded rules: unknown_rune 2, no_plan 1, shield_decision 1. A frame with another end', text)
        self.assertRegex(text, r"NOT decided with this store: 2 frames: .*: \['c', 'd'\]")

    def test_the_saved_answers_beside_the_reader(self):
        self.assertEqual(et.beside('heart', 'Water^', False), dict(reader='Water^', sure=False, says='other colour'))
        self.assertEqual(et.beside('heart', 'Hurricane', False)['says'], 'no colour')
        self.assertEqual(et.beside('heart', 'Heart', True)['says'], 'same')
        text = self.printed([dict(name=et.SHEET, saved=[dict(frame='x/y.png', cell='1,1', user='heart:normal', handling='', **et.beside('heart', 'Fire', True))]), dict(name='x/a', saved=[]),
                             dict(name='x/z', saved=[dict(frame='x/z', board='x/z', cell='2,1', user='fire:normal', **et.beside('fire', 'Fire', True))])])
        self.assertIn('(1 rune answers on 1 frames) and 2 planning frames', text)
        self.assertIn('| the rune answers of the sheet, on the frame of the question | sure: other colour | 1 | 1 |', text)
        self.assertIn('| x/y.png | 1,1 | heart:normal | Fire |', text)

    def test_the_time_table_changes_the_provisional_file_alone(self):
        """The three plans of a frame that ends in a path: between the first and the second one the writer of the store has written provisional.jsonl and no other file."""
        with tempfile.TemporaryDirectory() as tmp:
            review, path = store(tmp), picture(tmp, 'asked', tb.PLAIN)
            et.Answers(review, Path(tmp)).give(path, '2,2', 'water', 'normal')   # an old record of the copy
            (Path(tmp) / 'run.raw').write_bytes(tb.frame())
            seen = []

            class Desk:
                shots = Path(tmp)
                ask = staticmethod(lambda case, rules: dict(code='path', cells=[], check=None))
                again = staticmethod(lambda: seen.append({k: v for k, v in content(review).items()}) or dict(code='path', ms=dict(total=1)))
            rows = list(et.timed(Desk, et.Answers(review, Path(tmp)), dict(name='run', file='run.raw', code='path'), 1))
        self.assertEqual([row['what'] for row in rows], ['the answers in memory', 'after a change of provisional.jsonl alone', 'the next plan'])
        self.assertEqual({name for name in seen[0] | seen[1] if seen[0].get(name) != seen[1].get(name)}, {'provisional.jsonl'})
        self.assertEqual(seen[1], seen[2])

    def test_the_time_table_with_answers(self):
        """Two cells are asked, one after the other; the first check before the touch comes too late. Each step is one row, and at the end the copy has no answer of the run."""
        with tempfile.TemporaryDirectory() as tmp:
            review, path = store(tmp), picture(tmp, 'asked', tb.PLAIN)
            et.Answers(review, Path(tmp)).give(path, '5,4', 'water', 'normal')   # an old record of the copy
            (Path(tmp) / 'run.raw').write_bytes(tb.frame())
            late = iter(['capture_too_old', 'go', 'go'])

            def planned():
                stops = [cell for cell in ('2,2', '4,3') if not any(review_queue.item(review, key)['col'] == int(cell[0]) and review_queue.item(review, key)['row'] == int(cell[2]) for key in judge_store.load(review))]
                return dict(code='unknown_rune', check='cell check', cells=[(stops[0], 'Water')]) if stops else dict(code='path', plan='p')

            class Desk:
                shots = Path(tmp)
                ask = staticmethod(lambda case, rules: planned())
                again = staticmethod(planned)
                another = staticmethod(lambda raw: raw)
                confirm = staticmethod(lambda plan, live: dict(code=next(late), text='', age_ms=1, ms={}))
            before = content(review)
            rows = list(et.timed(Desk, et.Answers(review, Path(tmp)), dict(name='run', file='run.raw', code='unknown_rune'), 1))
            self.assertEqual(content(review), before)
        self.assertEqual([(row['what'].split(',')[0], row['code']) for row in rows[3:]], [('the record of one answer (item and store)', None), ('the first plan after an answer', 'unknown_rune'), ('the record of one answer (item and store)', None),
                         ('the first plan after an answer', 'path'), ('the next plan with the answers', 'path'), ('the check before the touch', 'capture_too_old'), ('the check before the touch', 'go'), ('the next plan with the answers', 'path'), ('the check before the touch', 'go')])


if __name__ == '__main__':
    unittest.main()
