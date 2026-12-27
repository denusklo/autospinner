"""Work order 161 (issue #144): the parts of the board pane that need no service (board_pane.py): the set of a request, the square, the words of the marks, the records with their confirm on the PC, and the
memory. The service around them is in test_board_service.py. No recordings, no saved answer of the user, no device: made-up frames and a made-up answer store in a temporary folder; the writers of the
real answer store refuse their work while a test runs (editor_table.answers_from)."""
from collections import namedtuple
import contextlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_bridge as tb  # noqa: E402  (the frames of the bridge tests)
import test_editor_table as te  # noqa: E402  (the made-up boards and the made-up answer store)
import answers  # noqa: E402
import ask_user  # noqa: E402
import badge_kind  # noqa: E402
import board_answers  # noqa: E402
import board_pane as bp  # noqa: E402
import cv2  # noqa: E402
import drag  # noqa: E402
import editor_table  # noqa: E402
import grid_board  # noqa: E402
import judge_policy  # noqa: E402
import judge_store  # noqa: E402
import known_states  # noqa: E402
import marks  # noqa: E402
import numpy as np  # noqa: E402
import owner_cells  # noqa: E402
import pane_answer  # noqa: E402
import review_queue  # noqa: E402
import review_ui  # noqa: E402
import special_cells  # noqa: E402
import spin_one  # noqa: E402
import state_kinds  # noqa: E402
import symbol_runes  # noqa: E402
import turn  # noqa: E402

KOTLIN = HERE.parent / 'android' / 'app' / 'src' / 'main' / 'kotlin' / 'dev' / 'autospinner' / 'client' / 'ui' / 'HiddenFrames.kt'
SESSION = '20261226-120000-0a0b'
Seen = namedtuple('Seen', 'state confident')
Marks = namedtuple('Marks', 'go end skulls noentry locked position', defaults=(None, None, (), {}, {}, {}))
FRAME = drag.raw_frame(tb.frame())
PLAIN = [turn.NAMES[letter] for letter in turn.PLAIN]   # the labels of the gallery board
LETTERS = [''.join(turn.PLAIN[6 * y:6 * y + 6]) for y in range(5)]
HARMLESS = owner_cells.Shown(0.0, 'plain', 'w', 0.0, 0.0)   # owner_cells.look_of the picture of a plain rune


class Set(unittest.TestCase):
    def test_the_order_of_the_board_and_no_set(self):
        entry = lambda cell, base='w', touch=True: dict(cell=cell, base=base, touch=touch)   # noqa: E731
        cells = bp.cells_of(dict(frame='f7', cells=[entry('3,1', 'h'), entry('5,0', 'f', False), entry('0,1')]))
        self.assertEqual(list(cells.items()), [((5, 0), ('f', False)), ((0, 1), ('w', True)), ((3, 1), ('h', True))])
        self.assertEqual(bp.echo(cells), [entry('5,0', 'f', False), entry('0,1'), entry('3,1', 'h')])
        self.assertEqual(bp.warning(cells), ['Your runes: 5,0 Fire (not touched); 0,1 Water; 3,1 Heart.'])
        for body in ({}, dict(cells=[]), dict(cells=None), dict(frame='f7', cells=[])):   # an empty list is no set, also beside a new picture
            self.assertEqual((bp.cells_of(body), bp.echo({}), bp.warning({})), ({}, [], []))
        everything = [entry(bp.text_of(cell), 'l') for cell in reversed(bp.BOARD)]
        self.assertEqual(list(bp.cells_of(dict(frame='f7', cells=everything))), bp.BOARD)

    def test_anything_else_is_refused(self):
        good = dict(cell='3,1', base='h', touch=True)
        for cells in ({}, 'x', 3, [good, dict(good, base='w')], [dict(good, cell='3,1 ')], [dict(good, cell='٣,1')], [dict(good, cell='-1,0')], [dict(good, base='wfgldh')], [dict(good, base=None)], [dict(good, touch=0)], [[]]):
            with self.subTest(cells), self.assertRaises(ValueError):
                bp.cells_of(dict(frame='f7', cells=cells))
        with self.assertRaisesRegex(ValueError, 'only with `frame`'):
            bp.cells_of(dict(cells=[good]))


class Square(unittest.TestCase):
    def test_the_numbers_are_those_of_the_app(self):
        text = KOTLIN.read_text(encoding='utf-8')
        number = lambda name: int(re.search(rf'const val {name} = (\d+)', text)[1])   # noqa: E731
        self.assertEqual((bp.SQUARE, bp.SIZE, bp.NEAR), ((number('X'), int(re.search(r'val RULES = Mark\(X, (\d+)\)', text)[1])), number('SIZE'), number('NEAR')))
        self.assertIn('const val COLOR = 0xFFFF00FF.toInt()', text)
        self.assertIn('val quarter = SIZE / 4\n        return listOf(mark.y + quarter, mark.y + 3 * quarter).flatMap { y -> listOf(mark.x + quarter, mark.x + 3 * quarter).map { x -> x / 2 to y / 2 } }', text.replace('\r\n', '\n'))
        self.assertIn('level(0) > 255 - NEAR && level(1) < NEAR && level(2) > 255 - NEAR', text)
        self.assertEqual(bp.POINTS, ((605, 7), (605, 13), (611, 7), (611, 13)))

    def test_each_point_and_each_channel(self):
        lamp = FRAME.copy()
        for at in bp.POINTS:
            lamp[at] = (196, 59, 196)   # the last value of each channel that still counts
        self.assertTrue(bp.square(lamp))
        self.assertEqual(bp.distances(lamp), (59,) * 4)
        for at in bp.POINTS:
            for wrong in ((195, 59, 196), (196, 60, 196), (196, 59, 195)):
                near = lamp.copy()
                near[at] = wrong
                self.assertFalse(bp.square(near), (at, wrong))
        self.assertFalse(bp.square(FRAME))

    def test_a_native_picture(self):
        native = cv2.resize(FRAME, (1080, 2340))
        x, y = bp.SQUARE
        native[y:y + bp.SIZE, x:x + bp.SIZE] = (255, 0, 255)
        _, frame, kind = tb.seam.decode(cv2.imencode('.png', native)[1].tobytes())   # a result can come as a native picture
        self.assertEqual((kind, bp.square(frame)), ('png1080', True))


class Words(unittest.TestCase):
    def test_the_table(self):
        for word, label in bp.WORDS.items():
            self.assertLessEqual(len(word), 12)
            self.assertRegex(word, r'^[A-Za-z][A-Za-z-]*$')
            self.assertGreater(len(label), 8, word)
        self.assertEqual(set(owner_cells.MARKS) - set(bp.WORDS), set())
        self.assertFalse(set(owner_cells.MARKS) & {*bp.BOARD_WORDS, *bp.LOOK_WORDS})

    def test_every_name_of_the_tools_has_a_word(self):
        """A new kind of a reader fails here until it has a word, or a place in the list of the names that are none."""
        self.assertEqual(set(state_kinds.RECOGNISED_STATES) - set(owner_cells.KINDS), {'fogged', 'unclear_fog', 'purify_mark'})   # `look` has the first and the last one; an unclear fog is `?`
        self.assertEqual(set(owner_cells.KINDS.values()) - set(owner_cells.MARKS), set())
        self.assertEqual(set(special_cells.BLOCK_LABELS), {'Fog', 'Fog?', 'PurifyMark', bp.DARK})
        self.assertEqual(set(vars(marks.Marks(None, None, set()))), {'go', 'end', 'skulls', 'noentry', 'locked', 'position'})
        source = (turn.PHONE / 'autospin.js').read_text(encoding='utf-8')
        label = re.search(r'const cellLabel = .*?;\n', source.replace('\r\n', '\n'), re.S)[0]
        signs = set(re.findall(r"\? '([^'\w])' : ''", label))
        self.assertEqual(signs - set(owner_cells.SIGNS), {'^', '+', '@'})   # a glow and a rim are judged by more than the sign (owner_cells.named); the GO tag has its own reader
        self.assertEqual(set(re.findall(r"'(Hurricane|Badge\?|Shock\?)'", label)), {'Hurricane', 'Badge?', 'Shock?'})

    def look(self, labels, kinds=None, found=Marks(), shocked=(), halo=(), grey=None, enhanced=None, shields=None, badges=badge_kind.NONE, rims=None, looks=None, cells=(), **more):
        """The Look of a made-up reading: LABELS {cell: label, or (label, False)} on the gallery board, KINDS {cell: [Seen]}, RIMS {cell: the glass-shield score}, LOOKS {cell: owner_cells.look_of}."""
        named = [(name, True) for name in PLAIN]
        for (x, y), label in labels.items():
            named[6 * y + x] = label if isinstance(label, tuple) else (label, True)
        text = '[TOS] CELL_RGB=' + ','.join(f'{name}:1.2.3:{0 if sure else 1}' for name, sure in named) + '\n'
        notes = bp.Notes()
        notes.said = dict(remember_badges=(FRAME, (text,), None), recognise=(FRAME, (), state_kinds.Recognised(kinds or {}, {})), enhanced_marks=(FRAME, (), (enhanced or {}, [])), shield_marks=(FRAME, (), (shields or {}, [])))
        notes.said.update(more)
        scores, shown = iter([(rims or {}).get(cell, 0.1) for cell in bp.BOARD]), iter([(looks or {}).get(cell, HARMLESS) for cell in bp.BOARD])
        with patch.multiple(marks, analyse=lambda frame: found, find_shocked=lambda frame: set(shocked), halo_cells=lambda frame: set(halo)), patch.object(symbol_runes, 'monochrome_board', lambda frame: grey), \
                patch.object(special_cells, 'badges_of', lambda frame: badges), patch.object(state_kinds, 'blessed_score', lambda tile: next(scores)), \
                patch.object(owner_cells, 'look_of', lambda tile: next(shown)):
            return bp.look(notes, FRAME.copy(), cells)

    def test_a_plain_board(self):
        seen = self.look({})
        self.assertEqual((''.join(seen.rows), seen.marks), (''.join(turn.PLAIN), {}))

    def test_a_letter_only_from_a_reader_that_reads_a_colour(self):
        """The mark of one cell (2,1), and the letter beside it. The names are those of owner_cells.named; the base of a label that the reader flags is never a letter."""
        sure = lambda state: {(2, 1): [Seen(state, True)]}   # noqa: E731
        letter, at = turn.PLAIN[8], (2, 1)
        for label, more, word, base in (
                ('Water+', dict(kinds=sure('blessed'), shields={at: 'd@'}), 'shield', 'd'),          # the colour under the shield is the one that the tools gave to the solver
                (None, dict(rims={at: 0.59}), 'shield', letter),                                     # a rim of glass on a rune that the reader calls plain
                ('Water+', dict(looks={at: HARMLESS._replace(look='weathered')}), '?', '?'),          # a weathered rune: a harmless look that the PC does not know
                ('Water+', {}, 'unclear', '?'),                                                       # a sign that nothing explains
                ('Dark+', dict(looks={at: HARMLESS._replace(core=0.56, look='weathered')}), 'unclear', '?'),   # a frozen Heart under the pink crystal (review 161)
                (None, dict(looks={at: HARMLESS._replace(core=0.56)}), 'unclear', letter),            # a rune that the reader calls plain, with a look that nobody knows
                (None, dict(looks={at: HARMLESS._replace(corner=0.35)}), 'unclear', letter),          # the same for a sign in the corner of a badge
                ('Fire#', dict(kinds=sure('frozen'), shocked=[at]), 'frozen', '?'),
                ('Water^', dict(kinds={at: [Seen('sticky', False)]}), 'glow', '?'),
                ('Water^', dict(kinds=sure('sticky')), 'sticky', '?'),
                ('Water^', dict(shocked=[at]), 'shocked', '?'),
                ('Water^', dict(enhanced={at: 'h'}), 'enhanced', 'h'),
                ('Light$', dict(enhanced={at: 'g'}), None, 'g'),                                      # the sparks of END beside it: a plain rune, by the tools
                ('Light$', {}, 'fire', '?'),
                ('Dark*', {}, 'thorn', '?'),
                (('Water', False), {}, '?', '?'),                                                     # a colour that the reader is not sure of
                ('Badge?Heart/Fire', dict(badges=badge_kind.Badges({}, {at: ('Heart/Fire', 'two colours')}, {}, {})), 'badge', '?'),
                ('Badge?Heart/Fire', dict(badges=badge_kind.Badges({}, {at: ('Heart/Fire', 'a Pandora skull')}, {}, {})), 'skull', '?'),
                ('Hurricane', {}, 'hurricane', '?'),
                ('Hurricane', dict(grey={}), 'black-white', '?'),
                ('Fog', {}, 'fog', '?'), ('Fog?', {}, '?', '?'), ('PurifyMark', {}, 'purify', '?'),
                (None, dict(found=Marks(skulls={at})), 'skull', letter),                              # a mark on a rune that the reader knows
                ('Wood+', dict(found=Marks(go=at, end=(5, 4))), 'GO', '?'),
                ('Wood+', dict(found=Marks(go=at, end=(5, 4)), mark_info=(FRAME, (), dict(exempt={at: 'Wood', (5, 4): 'Light'}, plain={}))), 'GO', 'g'),
                ('Fire#', dict(found=Marks(noentry={at: 'Water'}), mark_info=(FRAME, (), dict(exempt={at: 'Water'}, plain={}))), 'ice', 'w'),   # (the sign `#` comes first in the names of the tools)
                (None, dict(found=Marks(noentry={at: 'Water'})), 'no-entry', letter),
                (None, dict(found=Marks(locked={at: 'Wood'})), 'lock', letter),
                ('Dark+', dict(found=Marks(position={at: 'Dark'}), info_marks=(FRAME, (), ({at: 'Dark'}, [], {}))), 'brackets', 'd'),
                (None, dict(kinds=sure('shot')), 'shot', letter),
                (None, dict(halo=[at]), 'glow', letter),                                              # lightning over a rune that the reader of the board does not flag
                (None, dict(kinds={at: [Seen('sticky', False)]}), 'glow', letter)):                   # a haze whose look is new
            with self.subTest(label=label, more=more):
                seen = self.look({at: label} if label else {}, **more)
                self.assertEqual((seen.marks.get(at), seen.rows[1][2]), (word, base))
                others = [cell for cell in bp.BOARD if cell != at and cell != more.get('found', Marks()).end]
                self.assertEqual([(bp.letter_at(seen, (x, y)), seen.marks.get((x, y))) for x, y in others], [(turn.PLAIN[6 * y + x], 'black-white' if 'grey' in more else None) for x, y in others])

    def test_no_reading(self):
        self.assertIsNone(self.look({(0, 0): 'Dim'}))   # a dark board
        self.assertIsNone(self.look({}, remember_badges=(FRAME, ('[TOS] ABORT=puzzle_outline cells=1,2\n',), None)))   # the outline of a shape: the reader named no cell
        self.assertIsNone(bp.look(bp.Notes(), FRAME))   # the tools did not come to the reading
        other = FRAME.copy()
        other[700, 100] ^= 255
        self.assertIsNone(self.look({}, remember_badges=(other, ('[TOS] ORDINARY_CELLS=' + ','.join(PLAIN),), None)))   # what the tools read of another picture says nothing about this one

    def test_a_light_rune_that_is_dimmed(self):
        """The orange no-entry sign dims a Light rune, and no other reader names it (work order 160). The tools ask it of a Light rune alone, and another mark of the rune has its own name."""
        with patch.object(owner_cells, 'dimmed', lambda frame, cell: True):
            seen = self.look({(2, 1): 'Light', (3, 1): 'Water^'}, found=Marks(skulls={(2, 1)}), enhanced={(3, 1): 'l'})
        light = {cell: 'dimmed' for cell in bp.BOARD if turn.PLAIN[6 * cell[1] + cell[0]] == 'l'}
        self.assertEqual(seen.marks, {**light, (2, 1): 'skull', (3, 1): 'dimmed'})
        self.assertEqual((seen.rows[1][2:4], len(light) > 3), ('ll', True))   # it stays Light in `rows`

    def test_the_names_of_a_stop(self):
        for text, words in (('owner_cell_mark:1,1 skull and brackets; 2,2 dimmed: the readers see a mark on a rune that the owner set. dimmed: not taken', {(1, 1): 'skull', (2, 2): 'dimmed'}),
                            ('owner_cell_mark:0,0 3,1 5,4 outline: runes that the owner set on a board with the outline of a shape', {(0, 0): 'outline', (3, 1): 'outline', (5, 4): 'outline'}),
                            ('owner_cell_mark:0,0 black-white: a black-and-white board', {(0, 0): 'black-white'}), ('owner_cell_mark', {}), ('unknown_or_special_cell:2,2', {})):
            self.assertEqual(bp.said(text), words)
            self.assertEqual(set(words.values()) - set(bp.WORDS), set())
        # review 161B, N1: only `skull` alone and `brackets` alone are taken with "Don't touch"
        for head, helps in (('1,1 skull', True), ('0,0 3,1 brackets', True), ('1,1 skull; 2,2 brackets', True), ('1,1 skull and brackets', False), ('1,1 skull; 2,2 dimmed', False), ('2,2 frozen', False), ('0,0 black-white', False), ('0,0 grid', False)):
            self.assertIs(bp.box_helps(f'owner_cell_mark:{head}: the readers see a mark on a rune that the owner set. skull: taken only when the route does not touch it'), helps, head)
        self.assertEqual([name for name, (free, _) in owner_cells.MARKS.items() if free], ['skull', 'brackets'])
        self.assertIs(bp.box_helps('owner_cell_mark'), False)
        self.assertEqual(bp.field('f1', bp.Look(LETTERS, {(3, 3): '?', (1, 0): 'skull'}), {}, {})['marks'], {'1,0': 'skull', '3,3': '?'})
        self.assertEqual(list(bp.field('f1', bp.Look(LETTERS, {(3, 3): '?', (1, 0): 'skull'}), {}, {})['marks']), ['1,0', '3,3'])   # in the order of the board

    def test_a_board_that_no_set_cell_opens(self):
        """The word of each cell is the name with which the tools refuse every set cell there (owner_cells.whole_board), so the pane says it before the owner sets one."""
        read = {cell: ('Water', 'both') for cell in bp.BOARD}
        with patch.object(symbol_runes, 'dragon_board', lambda frame: {**read, (4, 1): (None, 'unreadable')}):
            seen = self.look({})
        self.assertEqual((''.join(seen.rows), seen.marks, seen.closed), (''.join(turn.PLAIN), dict.fromkeys(bp.BOARD, 'dragon'), True))
        with patch.object(symbol_runes, 'dragon_board', lambda frame: read):   # each rune is read: the tools take a set cell there
            self.assertEqual(self.look({}), (LETTERS, {}, False))
        names = set(re.findall(r'owner_cell_mark:\{first\} ([\w-]+):', Path(owner_cells.__file__).read_text(encoding='utf-8')))
        names |= set(re.findall(r"owner_cell_mark:' \+ owner_rules\.text\(.*\) \+ ' ([\w-]+):", Path(spin_one.__file__).read_text(encoding='utf-8')))
        self.assertEqual(names, {'black-white', 'dragon', 'outline', 'grid', 'glow'})
        self.assertEqual(names - set(bp.WORDS), set())

    def test_under_the_green_grid(self):
        """Work order 164: the readers of the tools got the picture with the grid taken out, and that one counts here. A Pandora skull lies above the grid: it is looked for on the picture as it came."""
        raw, notes = grid_board.lay(FRAME, 0.4), bp.Notes()
        said = dict(remember_badges=(FRAME, ('[TOS] ORDINARY_CELLS=' + ','.join(PLAIN),), None), recognise=(FRAME, (), state_kinds.Recognised({}, {})))
        with patch.object(marks, 'analyse', lambda frame: marks.Marks(None, None, {(4, 1)} if np.array_equal(frame, raw) else {(0, 2)})), patch.object(special_cells, 'badges_of', lambda frame: badge_kind.NONE):
            notes.said = dict(said, look=(raw, (), grid_board.Look(0.4, 1.0, FRAME.copy())))
            seen = bp.look(notes, raw)
            self.assertEqual((''.join(seen.rows), seen.marks, seen.closed), (''.join(turn.PLAIN), {(4, 1): 'skull', (0, 2): 'skull'}, True))
            self.assertTrue(bp.together(None, seen, {}).closed)
            notes.said = dict(said)
            self.assertIsNone(bp.look(notes, raw))        # the tools did not take the grid out of this picture: they read no rune on it
            self.assertFalse(bp.look(notes, FRAME).closed)

    def test_the_owner_does_not_change_what_the_pc_reads(self):
        first = bp.Look(['wwwwww'] * 4 + ['w?wwww'], {(1, 4): '?', (0, 0): 'skull'})
        later = bp.Look(['hwwwww'] + ['wwwwww'] * 3 + ['whwwww'], {(0, 0): 'skull'})
        self.assertEqual(bp.together(first, later, {(1, 4): ('h', True), (0, 0): ('h', True)}), first)
        self.assertEqual(bp.together(None, later, {(1, 4): ('h', True)}), later)
        self.assertEqual(bp.together(first, None, {}), first)
        self.assertEqual(bp.together(None, later, {}, [(3, 3), (0, 0)]).marks, {(0, 0): 'skull', (3, 3): '?'})   # a rune that the check of the cells refused; a word stays
        self.assertIsNone(bp.together(None, None, {}))

    def test_the_reader_of_the_set_cells_speaks_alone(self):
        """In a plan with set cells a letter that a tool gives for such a cell can be the one of the owner."""
        said = dict(enhanced={(2, 1): 'h'}, info_marks=(FRAME, (), ({(3, 1): 'Heart'}, [], {})))
        for cells, letters in (((), 'hh'), ({(2, 1): ('h', True), (3, 1): ('h', True)}, '??')):
            self.assertEqual(self.look({(2, 1): 'Water^', (3, 1): 'Water+'}, cells=cells, **said).rows[1][2:4], letters)


class Store(unittest.TestCase):
    """A made-up answer store for each test."""
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()   # (macOS: the temp folder is behind a link, and an item names its picture by the resolved path)
        self.review = te.store(self.tmp)
        self.enterContext(editor_table.answers_from(self.tmp))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def write(self, new, frame=None, frame_id='f7'):
        return bp.write(self.review, SESSION, frame_id, FRAME if frame is None else frame, new)

    def record(self, cell):
        found, = (record for record in judge_store.load(self.review).values() if record['cell'] == cell)
        return found


class Records(Store):
    def test_what_is_new(self):
        seen = bp.Look(['w?wwww'] + ['w?wwww'] + ['wwwwww'] * 3, {(1, 0): '?', (2, 0): 'skull', (3, 0): '?', (0, 1): 'brackets', (1, 1): 'badge'})
        cells = {(0, 0): ('w', True), (1, 0): ('w', True), (2, 0): ('w', False), (3, 0): ('w', False), (4, 0): ('d', False), (5, 0): ('w', False), (0, 1): ('h', False), (1, 1): ('h', True)}
        # no colour, a mark that nobody names, another colour, a badge without a colour. Not the two that repeat the PC, and no `normal` for a skull or brackets
        self.assertEqual(bp.to_learn(seen, cells), {(1, 0): 'w', (3, 0): 'w', (4, 0): 'd', (1, 1): 'h'})

    def test_the_record_and_its_picture(self):
        self.assertEqual(self.write({(3, 1): 'h', (0, 4): 'w'}), [((3, 1), 'h', ''), ((0, 4), 'w', '')])
        record = self.record('3,1')
        self.assertEqual({k: record[k] for k in ('who', 'base', 'states', 'handling', 'status', 'session', 'session_frame', 'cell')},
                         dict(who='app', base='heart', states=['normal'], handling=review_queue.ORDINARY, status='provisional', session=SESSION, session_frame='f7', cell='3,1'))
        self.assertFalse({'model', 'confidence'} & set(record))
        path, = (self.review / bp.PICTURES).iterdir()
        self.assertTrue(np.array_equal(cv2.imread(str(path)), FRAME))   # the pixels of the recorder
        item = review_queue.item(self.review, record['key'])
        self.assertEqual((Path(item['files']['pre']), item['col'], item['row'], item['run']), (path, 3, 1, bp.PICTURES))
        self.assertEqual(review_queue.sheet(self.review)[record['key']]['who'], '')   # no answer of the user: it trains nothing
        self.write({(5, 0): 'l'})
        self.assertEqual(len(list((self.review / bp.PICTURES).iterdir())), 1)   # one picture for one frame

    def test_a_record_that_the_store_refuses_stops_no_other(self):
        self.write({(3, 1): 'h'})
        judge_store.mark_wrong(self.review, self.record('3,1')['key'])
        (first, second) = self.write({(3, 1): 'h', (4, 1): 'd'})
        self.assertRegex(first[2], '^StoreError: ')
        self.assertEqual((second, self.record('4,1')['base']), (((4, 1), 'd', ''), 'dark'))

    def test_the_readme_names_the_folder(self):
        self.assertTrue(re.search(rf'`phone/datasets/review/{bp.PICTURES}/`[^\n]*[Dd]o not delete', (HERE / 'README.md').read_text(encoding='utf-8')), 'README.md must name the folder and say: do not delete')


class Tty(io.StringIO):
    def isatty(self):
        return True


class Confirm(Store):
    """The act of the owner on the PC, each of its three ways, for a record of a played set. Before it nothing is trained; after `correct` it is his answer, with the origin in the remark."""
    REMARK = f'answer of the user in the phone app (session folder {SESSION}, frame f7, cell 3,1)'

    def setUp(self):
        super().setUp()
        self.write({(3, 1): 'h'})
        self.key, self.stamp = self.record('3,1')['key'], self.record('3,1')['time']
        self.assertIsNone(judge_store.user_row(self.review, self.key))

    def ran(self, main, argv, **more):
        out = io.StringIO()
        self.assertEqual(main([*argv, '--review', str(self.review)], out, **more), 0, out.getvalue())
        return out.getvalue()

    def confirmed(self, channel):
        row = judge_store.user_row(self.review, self.key)
        self.assertEqual((row['base'], row['state'], row['handling'], row['remarks']), ('heart', 'normal', review_queue.ORDINARY, f'confirmed by the user in the {channel}: {self.REMARK}'))
        self.assertEqual(self.record('3,1')['status'], 'confirmed')

    def test_in_the_pane(self):
        """The way of the pi pane (.pi/extensions/ask-user, cell `confirm`): `pending`, then `confirm` with the channel."""
        item, = json.loads(self.ran(pane_answer.main, ['pending', '--datasets', str(self.tmp / 'data')]))['items']
        self.assertEqual((item['key'], item['source'], item['base'], item['col'], item['row'], item['stamp']), (self.key, 'app', 'heart', 3, 1, self.stamp))
        self.assertTrue(Path(item['crop']).is_file() and Path(item['frame']).is_file())
        said = json.loads(self.ran(pane_answer.main, ['confirm', '--key', self.key, '--verdict', 'correct', '--stamp', self.stamp, '--channel', 'pane', '--no-learn', '--datasets', str(self.tmp / 'data')]))
        self.assertEqual((said['confirmed'], said['source']), (self.key, 'app'))
        self.confirmed('pane')

    def test_on_the_page(self):
        server = review_ui.server(0, self.review)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close()))

        def ask(method, path, body=None):
            line = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=60)
            self.addCleanup(line.close)
            line.request(method, path, body, {'Content-Type': 'application/x-www-form-urlencoded'} if body else {})
            reply = line.getresponse()
            return reply.status, reply.read()
        status, text = ask('GET', '/provisional')
        self.assertEqual(status, 200)
        self.assertIn('your answer in the phone app', text.decode())
        self.assertEqual(ask('GET', f'/image/{self.key}/crop')[0], 200)
        self.assertEqual(ask('POST', '/confirm', urlencode(dict(token=server.token, id=self.key, verdict='correct', stamp=self.stamp)))[0], 303)
        self.confirmed('page')

    def test_in_the_terminal(self):
        text = self.ran(ask_user.main, ['confirm', '--no-learn', '--plain', '--datasets', str(self.tmp / 'data')], stdin=Tty('c\n'))
        self.assertIn('app says (your answer in the phone app, not a judge): type heart', text)
        self.confirmed('terminal')

    def test_wrong_ends_it(self):
        self.ran(pane_answer.main, ['confirm', '--key', self.key, '--verdict', 'wrong', '--stamp', self.stamp, '--datasets', str(self.tmp / 'data')])
        self.assertEqual(self.record('3,1')['status'], 'wrong')
        self.assertIsNone(judge_store.user_row(self.review, self.key))


class Closed(Store):
    def test_a_record_opens_nothing_at_the_gate_on_any_device(self):
        """The entry `app` of judge-policy.json is closed. The same store with an open entry is the control: there the record is an answer on a phone."""
        spotted = drag.raw_frame(tb.frame(te.spotted((2, 2))))
        self.write({(2, 2): 'w'}, spotted)
        board = turn.tiles(drag.board(spotted))
        policy = json.loads(judge_policy.POLICY_FILE.read_text(encoding='utf-8'))
        crop = (self.review / 'items' / self.record('2,2')['key'] / 'crop.png').read_bytes()
        for name, device in (('phone', dict(TOS_SERIAL='BRIDGE')), ('no serial', {}), ('emulator', dict(TOS_SERIAL='emulator-5554')), ('fake', dict(TOS_FAKE_SESSION='x1'))):
            with self.subTest(name), patch.dict(os.environ):
                for key in ('TOS_SERIAL', 'ANDROID_SERIAL', 'TOS_FAKE_SESSION'):
                    os.environ.pop(key, None)
                os.environ.update(device)
                self.assertEqual(judge_store.current(self.review)[0], [])
                self.assertEqual(list(board_answers.recent(self.review, board=board, similar=turn.answer_pixels)), [])   # rule b of the cell check
                self.assertFalse(known_states.KnownStates(self.review).covered(crop)[0])                                  # the cover of the check before the touch
                with self.assertRaisesRegex(turn.Stop, 'unknown_or_special_cell:2,2'):
                    turn.ordinary(drag.board(spotted), PLAIN, turn.atlas(), review=self.review)
        self.assertIs(policy['sources']['app']['open'], False)
        policy['sources']['app'].update(open=True)
        policy['sources']['app'].pop('closed')
        opened = self.tmp / 'policy.json'
        opened.write_text(json.dumps(policy), encoding='utf-8')
        self.assertEqual([record['cell'] for record, _ in judge_store.usable(self.review, judge_policy.load(opened), 'phone')], ['2,2'])

    def test_the_service_never_confirms(self):
        text = (HERE / 'board_pane.py').read_text(encoding='utf-8') + (HERE / 'core.py').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'set_status|mark_wrong|withdraw_app|judge_policy', text), [])


class Memory(Store):
    def setUp(self):
        super().setUp()
        self.answers, self.known = answers.Store(), bp.Known()
        self.seen = bp.Look(['??????'] + ['wwwwww'] * 4, {})   # the PC has no colour in the first row

    def proposals(self, frame=FRAME, seen=None):
        return self.known.proposals(frame, seen or self.seen, self.review, self.answers)

    @staticmethod
    def looks_like(*cells):
        """A frame of another board that has at each place of CELLS ({to: from}) the rune of the gallery board."""
        board = tb.other_board(2)
        for to, source in dict(cells).items():
            te.cell_of(board, *to)[:] = te.cell_of(tb.PLAIN, *source)
        return drag.raw_frame(tb.frame(board))

    def test_the_word_of_the_owner_comes_back_on_another_board(self):
        """The rune at 3,1 of the gallery board is Water."""
        self.assertEqual(self.proposals(), {})
        self.write({(3, 1): 'w'})
        frame = self.looks_like(((1, 0), (3, 1)))
        self.assertEqual(self.proposals(frame).get((1, 0)), 'w')
        self.assertNotIn((1, 1), self.proposals(self.looks_like(((1, 1), (3, 1)))))   # a cell with a colour of the PC gets no proposal
        self.assertEqual(self.proposals(frame, self.seen._replace(closed=True)), {})   # a board on which the tools take no set cell: nothing is proposed
        judge_store.withdraw_app(self.review, self.record('3,1')['key'], SESSION)
        self.assertEqual(self.proposals(frame), {})

    def test_two_colours_are_no_proposal(self):
        """A pale rune, on which the hue rule reads no colour: two words of the owner for the same picture."""
        frame = self.looks_like(((1, 0), (3, 1)), ((2, 3), (3, 1)))
        for x, y in ((1, 0), (2, 3)):
            te.cell_of(frame[620:], x, y)[15:75, 15:75] = 225
        self.write({(1, 0): 'h'}, frame)
        self.assertEqual(self.proposals(frame), {(1, 0): 'h'})
        self.write({(2, 3): 'd'}, frame)
        self.assertEqual(self.proposals(frame), {})
        judge_store.mark_wrong(self.review, self.record('2,3')['key'])
        self.assertEqual(self.proposals(frame), {(1, 0): 'h'})

    def test_a_word_that_its_own_picture_denies_is_no_memory(self):
        self.write({(3, 1): 'h'})   # a slip of the finger: the rune is Water
        self.assertEqual(self.record('3,1')['base'], 'heart')   # it waits for the confirm on the PC as every record
        self.assertEqual(self.proposals(self.looks_like(((1, 0), (3, 1)))), {})

    def test_the_answers_of_the_owner_on_the_pc(self):
        path = te.picture(self.tmp / 'run', 'old', tb.PLAIN)
        te.told_by_user(self.review, path, '3,1', 'water', 'weathered')
        te.told_by_user(self.review, path, '4,1', 'light', 'frozen', 'may be moved, does not dissolve')   # another handling: no plain colour
        frame = self.looks_like(((1, 0), (3, 1)), ((2, 0), (4, 1)))
        self.assertEqual({cell: base for cell, base in self.proposals(frame).items() if cell in ((1, 0), (2, 0))}, {(1, 0): 'w'})
        te.told_by_user(self.review, path, '3,1', 'water', 'weathered', 'do not touch')   # he corrects it: the old word is gone at once
        self.assertNotIn((1, 0), self.proposals(frame))
        te.told_by_user(self.review, path, '3,1', 'water', 'normal')                      # a new word comes with the next reading of the answers (each plan that comes to the check before the touch)
        self.assertNotIn((1, 0), self.proposals(frame))
        self.answers.KnownStates(self.review)
        self.assertEqual(self.proposals(frame).get((1, 0)), 'w')

    def test_the_short_way_is_the_comparison_of_rule_b(self):
        rng = np.random.default_rng(161)
        cells = turn.tiles(tb.PLAIN)
        small = {n: cv2.resize(cell, (90, 90)) for n, cell in enumerate(cells)}
        crops = [(letter, *bp._bounds(small[n])) for n, letter in enumerate(turn.PLAIN)]
        same = 0
        for n in rng.permutation(30)[:10]:
            cell = small[n].copy()
            size = int(rng.integers(1, 9))
            cell[20:20 + size, 30:30 + size] = 255 if n % 2 else 0   # a spot below and above the limits
            cell = np.roll(cell, int(rng.integers(-2, 3)), axis=int(rng.integers(0, 2)))
            for bottom in (False, True):
                full = {letter for letter, crop, _, _ in crops if turn.answer_pixels(cell, crop, bottom)}
                self.assertEqual(bp.near(cell, crops, bottom), full)
                same += bool(full)
        self.assertGreater(same, 0)


if __name__ == '__main__':
    unittest.main()
