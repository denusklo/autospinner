"""Work order 56: the STATUS line (status.py) from saved frames. No device, no input."""
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import make_wo118_fixtures as prompts
import marks
import ocr_cache
import screen
import status
import turn
import wave_change

ocr_cache.install()   # work order 60: OCR model output replayed from fixtures/ocr-cache.json (97 model runs took 16 s)

SHOTS = Path(os.environ.get('TOS_SHOTS') or turn.PHONE/'screenshots')
FIELDS = ('wave_changed', 'hp', 'enemy_cd', 'board', 'screen', 'changed', 'combos_seen')
_reader = None


def reader():
    global _reader
    _reader = _reader or screen.engine()
    return _reader


def fields(text):
    assert text.startswith('STATUS '), text
    out = dict(re.findall(r'(\w+)=(.*?)(?= \w+=|$)', text))
    assert all(k in out for k in FIELDS), text
    return out


class Format(unittest.TestCase):
    DATA = dict(warnings=[], result=False, dialog=[], buttons=[], transition=False, hp=(120, 200), enemy_cd=[2, 1], cd_complete=True,
                wave_counters=[])

    def test_battle_line_has_every_field(self):
        f = fields(status.line(self.DATA, board='ordinary', changed='yes', wave=2, verified=True))   # work order 63: a declared wave needs the enemy of the frame before
        self.assertEqual((f['wave'], f['hp'], f['enemy_cd'], f['board'], f['screen'], f['changed'], f['combos_seen']),
                         ('2', '120/200 (60%)', '2,1', 'ordinary', 'battle', 'yes', '?'))

    def test_unknown_fields_print_a_question_mark(self):
        f = fields(status.line(status.UNKNOWN))
        self.assertEqual((f['hp'], f['enemy_cd'], f['board'], f['screen'], f['changed']), ('?',) * 5)
        self.assertEqual(f['wave_changed'], 'unsure')   # work order 118: one wave signal: a line without a judged frame never says `no`
        self.assertNotIn('wave', f)   # wave= is a number or it is not there
        # an incomplete CD reading is not a list
        f = fields(status.line(dict(self.DATA, cd_complete=False), board='ordinary'))
        self.assertEqual(f['enemy_cd'], '?')
        # an impossible HP reading is not shown
        f = fields(status.line(dict(self.DATA, hp=(300, 200)), board='ordinary'))
        self.assertEqual(f['hp'], '?')
        self.assertEqual(f['screen'], 'other')

    def test_screens(self):
        self.assertEqual(status.screen_state(dict(self.DATA, result=True, hp=None)), 'result')
        self.assertEqual(status.screen_state(dict(self.DATA, dialog=['確定'])), 'dialog')
        self.assertEqual(status.screen_state(dict(self.DATA, warnings=['x'])), 'dialog')
        self.assertEqual(status.screen_state(dict(self.DATA, transition=True)), 'other')
        self.assertEqual(status.screen_state(dict(self.DATA, warnings=None)), '?')
        # a receipt behind a prompt is a dialog, not a result
        self.assertEqual(status.screen_state(dict(self.DATA, result=True, hp=None, buttons=['確定'])), 'dialog')

    def test_wave_only_from_a_single_valid_counter(self):
        self.assertEqual(status.wave_of(dict(wave_counters=[(3, 8)])), 3)
        self.assertIsNone(status.wave_of(dict(wave_counters=[None])))
        self.assertIsNone(status.wave_of(dict(wave_counters=[(3, 8), (4, 8)])))
        self.assertIsNone(status.wave_of(dict(wave_counters=[(9, 8)])))

    def test_non_battle_screens_are_not_a_board(self):
        for state in ('dialog', 'result', 'other'):
            self.assertEqual(fields(status.line(status.UNKNOWN, state=state))['board'], 'not-a-board')

    def test_planned_combos_and_marks_are_appended(self):
        text = status.line(self.DATA, board='ordinary', planned='7', marks='skull:5,0')
        self.assertTrue(text.endswith('combos_planned=7 marks=skull:5,0'), text)
        self.assertEqual(status.planned_combos('[TOS] SOLVE ms=3 first=3 combos=7 chains=1'), '7')
        self.assertIsNone(status.planned_combos('no solve line'))

    def test_dim_board_and_special_limit(self):
        import drag
        frame = np.full((1170, 540, 3), 160, np.uint8)
        self.assertFalse(status.board_dim(frame))
        frame[drag.BOARD_TOP // 2:drag.BOARD_BOTTOM // 2] = 20
        self.assertTrue(status.board_dim(frame))

    def test_board_changed_from_two_frames(self):
        a = np.zeros((1170, 540, 3), np.uint8); b = a.copy()
        self.assertEqual(status.board_changed(a, b), 'no')
        b[700:790, 0:90] = 255   # one cell
        self.assertEqual(status.board_changed(a, b), 'yes')
        self.assertEqual(status.board_changed(a, np.zeros((10, 10, 3), np.uint8)), '?')


@unittest.skipUnless(SHOTS.is_dir(), 'saved local frames not available')
class SavedFrames(unittest.TestCase):
    def line(self, rel, **kw):
        path = SHOTS/rel
        if not path.is_file():
            self.skipTest(f'saved frame not available: {rel}')
        before = screen.read_frame(SHOTS/kw.pop('ref')) if 'ref' in kw else None
        return fields(status.build(screen.read_frame(path), reader(), before=before, **kw))

    def test_ordinary_arena_turn(self):
        f = self.line('arena-1209/b1/turn-loop-ff6be26c0f7b454e8308b7706471f2b0/turn-001.png',
                      ref='arena-1209/b1/turn-loop-ff6be26c0f7b454e8308b7706471f2b0/arena-start.png')
        self.assertEqual((f['hp'], f['enemy_cd'], f['board'], f['screen'], f['changed']),
                         ('232750/232750 (100%)', '1', 'ordinary', 'battle', 'no'))

    def test_changed_board_after_a_move(self):
        f = self.line('arena-1209/t2.png', ref='arena-1209/t1.png')
        self.assertEqual((f['screen'], f['changed']), ('battle', 'yes'))

    def test_special_cell_is_named(self):
        f = self.line('arena-run-20261203-192938/fire-full.png')
        self.assertEqual((f['board'], f['screen']), ('special:5,1', 'battle'))

    def test_victory_banner_over_the_board_is_not_a_battle(self):
        # review: arena-1209 drag-gate ...700.post.raw, the VICTORY banner dims the board (HP still readable)
        path = SHOTS/'arena-1209/drag-gate-1796815327703582700.post.raw'
        if not path.is_file():
            self.skipTest('saved frame not available')
        import drag
        text = status.build(drag.raw_frame(path.read_bytes()), reader())
        f = fields(text)
        self.assertEqual((f['screen'], f['board']), ('other', 'not-a-board'), text)

    def test_result_screen(self):
        f = self.line('arena-run-20261203-193524/b3/result.png')
        self.assertEqual((f['screen'], f['board'], f['hp']), ('result', 'not-a-board', '?'))

    def test_other_screen_is_not_a_battle(self):
        f = self.line('enota4-20261203-001504/dialog.png')
        self.assertNotEqual(f['screen'], 'battle')
        self.assertEqual(f['board'], 'not-a-board')


class OwnWords(unittest.TestCase):
    """Issue #94: three screens that are no board at rest had an ordinary word, and a read step counted on two of them. Small crops, no name and no number: fixtures/issue94/buoy-cells.png (free-1218/e_buoy,
    540x1170: cell 0,0 of s1, s3 and s5, three phases of the buoy, and the dimmed cell 1,0 of s1), fixtures/wo116/dim-rows.png (three rows behind a story dialog), fixtures/wo118 (the corners of an open prompt).
    Issue #163: fixtures/issue163/badge-cells.png (a Water rune with the badge of the human race, op-20261227/5/g5b; a Dark rune with the badge of the dragon race, story-1217/k6)."""
    FIXTURES = turn.HERE / 'fixtures'

    def frame(self, board):
        out = np.full((1170, 540, 3), 45, np.uint8)
        out[620:1070] = board
        return out

    def plain(self):
        return cv2.imread(str(self.FIXTURES / 'turn-plain.png'))

    def dark(self):
        rows = cv2.imread(str(self.FIXTURES / 'wo116' / 'dim-rows.png'))
        return np.vstack([rows, rows[:180]])

    def buoy(self, phase, *cells):
        """29 (or fewer) dimmed runes, and the rune with the buoy in PHASE (0 to 2) on each of CELLS."""
        crops = np.hsplit(cv2.imread(str(self.FIXTURES / 'issue94' / 'buoy-cells.png')), 4)
        board = np.vstack([np.hstack([crops[3]] * 6)] * 5)
        for x, y in cells:
            board[90*y:90*y + 90, 90*x:90*x + 90] = crops[phase]
        return board

    def line(self, board, run=None, read=None):
        """(the STATUS line, the lines above it) of a battle screen with BOARD."""
        notes = []
        with patch.object(turn, 'scan', lambda frame, reader: dict(Format.DATA)):
            return status.build(self.frame(board), None, run_dir=run, read=read, notes=notes, arena=True), notes

    def test_a_story_dialog_over_the_board_is_no_battle_screen_and_no_read_counts_there(self):
        with tempfile.TemporaryDirectory() as run:
            text, notes = self.line(self.dark(), run, 'unlisted')
            self.assertIn(' board=not-a-board screen=other ', text)
            self.assertTrue(text.endswith(' other=board_dark'), text)
            self.assertTrue(notes[0].startswith('READ_NOT_RECORDED: the screen is `other`'), notes)
            self.assertIsNone(wave_change.load_state(run))

    def test_a_board_with_the_start_buoy_names_the_place_of_the_buoy(self):
        text, _ = self.line(self.buoy(0, (0, 0)))
        self.assertIn(' board=special:start_buoy@0,0 screen=battle ', text)
        for phase in range(3):   # over the rune, half above it, fading
            for cell in ((0, 0), (5, 0), (2, 4)):
                self.assertEqual(marks.buoy_cell(self.frame(self.buoy(phase, cell))), cell, phase)
        no_rhombus = self.buoy(0)
        no_rhombus[90:180, 90:180] = self.plain()[90:180, 90:180]   # one plain rune at full brightness
        for name, board in (('dimmed runes alone', self.buoy(0)), ('two bright runes', self.buoy(0, (0, 0), (3, 2))), ('no rhombus', no_rhombus), ('a plain board', self.plain()), ('a dark board', self.dark())):
            self.assertIsNone(marks.buoy_cell(self.frame(board)), name)

    def test_a_badge_of_a_race_that_has_no_example_is_named(self):
        human, dragon = np.hsplit(cv2.imread(str(self.FIXTURES / 'issue163' / 'badge-cells.png')), 2)
        board = self.plain()
        self.assertIn(' board=ordinary ', self.line(board)[0])
        board[:90, 270:360], board[180:270, 90:180] = human, dragon
        self.assertIn(' board=special:badge_other@3,0+badge_other@1,2 screen=battle ', self.line(board)[0])
        self.assertIn(' board=special:badge_other:30 screen=battle ', self.line(np.vstack([np.hstack([human, dragon] * 3)] * 5))[0])   # one word: 30 cells are no animation (SPECIAL_LIMIT)

    def test_a_badge_with_a_known_emblem_keeps_its_word(self):
        cells = [status.HERE.parents[3] / 'phone' / 'tools' / 'fixtures' / 'badge-runes' / f'badge-{emblem}-water-01.png' for emblem in ('eye', 'butterfly')]
        board = self.plain()
        board[:90, 270:360], board[180:270, 90:180] = map(cv2.imread, map(str, cells))
        self.assertIn(' board=special:badge@3,0+badge@1,2 screen=battle ', self.line(board)[0])

    def test_the_buoy_on_a_portrait_and_the_other_special_cells(self):
        rows = cv2.imread(str(self.FIXTURES / 'wo116' / 'buoy-rows.png'))
        frame = self.frame(np.vstack([rows, rows[:180]]))
        for cells, want in (('ordinary', 'special:start_buoy@slot4'), ('?', 'special:start_buoy@slot4'), ('special:shield@1,0+shield@0,4', 'special:start_buoy@slot4+shield@1,0+shield@0,4'),
                            ('special:' + '+'.join(f'badge?@{i % 6},{i // 6}' for i in range(30)), 'special:start_buoy@slot4')):   # the dimming alone makes the badge reader doubt each cell
            with patch.object(status, '_read_cells', lambda f: (cells, None)):
                with patch.object(marks, 'find_buoy', lambda f: 4):
                    self.assertEqual(status.read_board(frame), (want, None))
                self.assertEqual(status.read_board(frame), (cells, None))   # no buoy on a portrait: the word of before

    def test_no_read_counts_while_the_game_waits_for_the_choice_of_a_skill(self):
        prompt = prompts.paint(self.frame(self.plain()), 'phone-heart/s5.png')[620:1070]
        with tempfile.TemporaryDirectory() as run:
            text, notes = self.line(prompt, run, 'unlisted')
            self.assertIn(' board=special:selection_prompt screen=battle ', text)
            self.assertTrue([note for note in notes if note.startswith('READ_NOT_RECORDED: the game waits for the choice of a skill')], notes)
            self.assertIsNotNone(wave_change.unread(run))
            self.assertFalse([note for note in self.line(prompt, run)[1] if note.startswith('READ_NOT_RECORDED')])   # nobody named a defender
            _, notes = self.line(self.plain(), run, 'unlisted')   # the choice is made: the read of the settled board counts
            self.assertFalse([note for note in notes if note.startswith('READ_NOT_RECORDED')], notes)
            self.assertIsNone(wave_change.unread(run))


class Docs(unittest.TestCase):
    def test_help_says_when_to_read_a_picture(self):
        for topic in ('spin', 'turn'):
            text = (turn.HERE/'help'/f'{topic}.txt').read_text(encoding='utf-8')
            self.assertIn('read a picture only when status shows', text.lower())

    def test_spin_sh_prints_the_status_line(self):
        text = (turn.HERE/'spin.sh').read_text(encoding='utf-8')
        self.assertIn('status.py" --capture', text)
        self.assertIn('--ref "$d/$name.ref.raw"', text)


class PreMoveFrame(unittest.TestCase):
    """Review 56 L: with no post-move sample the STATUS line must not show the HP, CD and wave of the frame BEFORE the move."""
    PRE = dict(warnings=[], result=False, dialog=[], buttons=[], transition=False, hp=(1000, 1000), enemy_cd=[3], cd_complete=True,
               wave_counters=[(2, 6)])

    def line(self, down):
        post = type('Post', (), {'final': None, 'final_frame': None, 'combos_seen': lambda self: None})()
        attempt = type('Attempt', (), {'down': down})()
        return turn.turn_status(post, dict(self.PRE), attempt, {}, None, None)

    def test_a_move_that_touched_down_shows_no_stale_hp_cd_or_wave(self):
        text = self.line(True)
        self.assertIn('hp=?', text); self.assertIn('enemy_cd=?', text); self.assertNotIn(' wave=', text); self.assertIn('wave_changed=unsure', text)
        self.assertIn('changed=?', text); self.assertIn('screen=battle', text)

    def test_a_move_that_never_touched_down_still_shows_the_frame_it_read(self):
        text = self.line(False)
        self.assertIn('hp=1000/1000 (100%)', text); self.assertIn('enemy_cd=3', text); self.assertIn('wave=2/6', text)
        self.assertIn('changed=no', text)


if __name__ == '__main__':
    unittest.main()
