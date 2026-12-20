"""Work order 93, item 2: boards with a known overlay animation (frost 寒之氣, burn 灼熱地型, grid 結界地型): the board comparison before the touch (drag.py --overlay NAME).

Replay-proven on the recorded frames of the main folder (phone/screenshots/gods-night/b, read only; skipped when they are not there):
  frost  精靈之力的共鳴 W2: m373, m376 and the references cd373, cd375, cd376 with their live gate captures (17 of cd373, the 16 refused sends of 2026-12-16 among them)
  burn   千變萬化的贋造魔女 W1: m387 to m391, cd390, cd391
  grid   二人一體的暴風之舞 BOSS bar 2: m366 to m368, cd368
  the comparison with the flag covers the route and the first batch; the plain comparison refuses the same pairs; a changed route cell still refuses.
NOT proven here: a move through the tool path on the phone with the flag (the sends m375, m376, m390, m391 landed under the commander's wrapper with the same idea).
"""
import re
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drag
import marks
import replay93
import special_cells

SHOTS = replay93.SHOTS
B = SHOTS / 'gods-night' / 'b' if SHOTS else None
HAVE = B is not None and (B / 'cd375.ref.raw').is_file() and (B / 'cd390.ref.raw').is_file()
EXPECT = {'m373': 'frost', 'm376': 'frost', 'm366': 'grid', 'm367': 'grid', 'm368': 'grid',
          'm387': 'burn', 'm388': 'burn', 'm389': 'burn', 'm390': 'burn', 'm391': 'burn'}
CASES = {'cd373': ('m373', 'frost'), 'cd375': ('m375', 'frost'), 'cd376': ('m376', 'frost'), 'cd390': ('m390', 'burn'), 'cd391': ('m391', 'burn'), 'cd368': ('m368', 'grid')}


def small(frame):
    return cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[0] == 2340 else frame


def lives_of(ref, plan):
    log = (B / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines()
    out = []
    for line in log:
        m = re.match(r'\S+ \| (drag-gate-\d+\.raw) \| ' + re.escape(ref) + r' \| ' + re.escape(plan) + r' \|', line)
        if m and (B / m[1]).is_file():
            out.append(m[1])
    return out


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
class PictureTests(unittest.TestCase):
    def test_the_named_frames_show_their_overlay_and_nothing_else(self):
        for name, overlay in EXPECT.items():
            with self.subTest(name):
                self.assertEqual(marks.find_overlays(small(replay93.frame_of(B / f'{name}.ref.png'))), {overlay})
        for name, overlay in (('cd373', 'frost'), ('cd375', 'frost'), ('cd376', 'frost'), ('cd390', 'burn'), ('cd391', 'burn'), ('cd368', 'grid')):
            with self.subTest(name):
                self.assertEqual(marks.find_overlays(replay93.frame_of(B / f'{name}.ref.raw')), {overlay})

    def test_the_live_captures_of_the_frost_sends_all_show_frost(self):
        lives = lives_of('cd373.ref.raw', 'm373.plan') + lives_of('cd375.ref.raw', 'm375.plan') + lives_of('cd376.ref.raw', 'm376.plan')
        self.assertGreaterEqual(len(lives), 19)
        for live in lives:
            with self.subTest(live):
                self.assertIn('frost', marks.find_overlays(replay93.frame_of(B / live)))

    def test_no_overlay_on_the_other_frames_and_not_on_a_green_beam(self):
        """The frames m360 to m404 that are not listed above (plain, shocked, GO and END, badges, shields, thorn) and the beam of 連環光牢 (m39, the same green strips as the grid, but bright)."""
        wrong = []
        for path in sorted(B.glob('m[34][0-9][0-9].ref.png')):
            if path.name[:4] in EXPECT or not 360 <= int(path.name[1:4]) <= 404:
                continue
            frame = small(replay93.frame_of(path))
            if frame.shape == (1170, 540, 3) and marks.find_overlays(frame):
                wrong.append(path.name)
        self.assertEqual(wrong, [])
        self.assertEqual(marks.find_overlays(replay93.frame_of(B / 'm39.ref.png')), set())
        self.assertEqual(marks.find_overlays(replay93.frame_of(B / 'm37.ref.png')), set())


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
class LimitedComparison(unittest.TestCase):
    def case(self, ref):
        plan, overlay = CASES[ref]
        text = (B / f'{plan}.plan').read_text(encoding='utf-8', errors='replace')
        path = drag.route(text)
        frame = replay93.frame_of(B / f'{ref}.ref.raw')
        ignored, line = drag.overlay_ignored(frame, overlay, text, path)
        return text, path, frame, ignored, line

    def test_the_frost_sends_that_were_refused_pass_with_the_flag(self):
        """cd375 and cd376 (m375, m376): the full comparison refused the live capture on edge cells off the route (before: 'Board comparison refused [(1, 0), (5, 0), (5, 3), (1, 4), (3, 4), (4, 4)]'); the commander's wrapper limited it to the route cells by hand."""
        for ref in ('cd375', 'cd376'):
            with self.subTest(ref):
                text, path, frame, ignored, line = self.case(ref)
                self.assertTrue(ignored)
                self.assertIn('recognised on the gate frame', line)
                reference = drag.read_board(B / f'{ref}.ref.raw')
                for live in lives_of(f'{ref}.ref.raw', f'{CASES[ref][0]}.plan'):
                    now = drag.read_board(B / live)
                    self.assertTrue(drag.compare_boards(reference, now)[0])
                    self.assertEqual(drag.compare_boards(reference, now, tuple(ignored))[0], [])
                self.assertFalse(set(path) & ignored)

    def test_the_burn_and_grid_references_are_recognised_and_limit_to_route_and_first_batch(self):
        for ref in ('cd390', 'cd391', 'cd368'):
            with self.subTest(ref):
                text, path, frame, ignored, line = self.case(ref)
                keep = {(x, y) for y in range(5) for x in range(6)} - ignored
                self.assertTrue(set(path) <= keep)
                self.assertTrue(special_cells.first_batch(text) <= keep)
                self.assertIn('ignored', line)

    def test_m373_the_route_runs_over_animated_frost_cells_so_the_comparison_may_still_refuse(self):
        """Honest result: the route of m373 uses 1,0 and 2,0 which the frost changes between two captures; with the flag 2 of 17 captures pass, the others still refuse on cells that the route uses."""
        text, path, frame, ignored, line = self.case('cd373')
        reference = drag.read_board(B / 'cd373.ref.raw')
        passed = refused = 0
        for live in lives_of('cd373.ref.raw', 'm373.plan'):
            bad, _ = drag.compare_boards(reference, drag.read_board(B / live), tuple(ignored))
            refused += bool(bad)
            passed += not bad
            self.assertTrue(set(bad) <= set(path) | special_cells.first_batch(text))
        self.assertEqual(passed + refused, 17)
        self.assertGreater(refused, 0)

    def test_a_changed_route_cell_still_refuses_and_a_changed_ignored_cell_does_not(self):
        text, path, frame, ignored, line = self.case('cd375')
        reference = drag.read_board(B / 'cd375.ref.raw')
        quiet = reference.copy()
        for x, y in sorted(ignored)[:2]:   # an ignored cell changes: no refusal
            quiet[90*y:90*y + 90, 90*x:90*x + 90] = 255 - quiet[90*y:90*y + 90, 90*x:90*x + 90]
        self.assertEqual(drag.compare_boards(reference, quiet, tuple(ignored))[0], [])
        x, y = path[len(path) // 2]
        loud = reference.copy()
        loud[90*y:90*y + 90, 90*x:90*x + 90] = 255 - loud[90*y:90*y + 90, 90*x:90*x + 90]   # a route cell changes: refusal
        self.assertEqual(drag.compare_boards(reference, loud, tuple(ignored))[0], [(x, y)])

    def test_a_frame_without_the_overlay_keeps_the_full_comparison(self):
        text, path, _, _, _ = self.case('cd375')
        plain = replay93.frame_of(B / 'm399.ref.png')
        ignored, line = drag.overlay_ignored(plain, 'frost', text, path)
        self.assertEqual(ignored, set())
        self.assertIn('not recognised on the gate frame', line)
        ignored, line = drag.overlay_ignored(replay93.frame_of(B / 'cd375.ref.raw'), 'burn', text, path)   # the wrong name for this overlay
        self.assertEqual(ignored, set())

    def test_the_plan_without_a_first_batch_keeps_the_full_comparison(self):
        text, path, frame, _, _ = self.case('cd375')
        stripped = re.sub(r'^\[TOS\] FIRST_WAVE_CLEARED=.*$', '', text, flags=re.M)
        ignored, line = drag.overlay_ignored(frame, 'frost', stripped, path)
        self.assertEqual(ignored, set())
        self.assertIn('names no first batch', line)

    def test_an_unknown_overlay_name_is_refused_and_the_option_is_parsed(self):
        self.assertEqual(drag.take_overlay_option(['a', '--overlay', 'frost', 'b']), (['a', 'b'], 'frost'))
        self.assertEqual(drag.take_overlay_option(['a']), (['a'], None))
        for bad in (['--overlay', 'snow'], ['--overlay'], ['--overlay', 'frost', '--overlay', 'burn']):
            with self.subTest(bad):
                with self.assertRaises(ValueError):
                    drag.take_overlay_option(bad)


@unittest.skipUnless(HAVE, 'the recordings of 2026-12-16 are not on this machine')
class TypedBoard(unittest.TestCase):
    def test_a_dark_rune_under_frost_is_never_read_as_water(self):
        """Review 93 round 1 (M): cell 5,4 of m373 to m376 is a Dark rune with a blue frost tint; 13 captures voted Water with shares up to 0.90 on 306 to 712 pixels. None may read now."""
        frames = [replay93.frame_of(B / n) for n in ('cd373.ref.raw', 'cd375.ref.raw', 'cd376.ref.raw')]
        frames += [replay93.frame_of(B / n) for ref, plan in (('cd373.ref.raw', 'm373.plan'), ('cd375.ref.raw', 'm375.plan'), ('cd376.ref.raw', 'm376.plan')) for n in lives_of(ref, plan)]
        self.assertGreaterEqual(len(frames), 20)
        for frame in frames:
            self.assertNotEqual(marks.read_cell(frame, 5, 4)[0], 'Water')

    def test_the_reader_names_a_colour_only_when_sure_and_agrees_with_the_typed_boards(self):
        for ref, plan in (('cd373.ref.raw', 'm373.plan'), ('cd375.ref.raw', 'm375.plan'), ('cd376.ref.raw', 'm376.plan'), ('cd390.ref.raw', 'm390.plan'), ('cd391.ref.raw', 'm391.plan'), ('cd368.ref.raw', 'm368.plan')):
            with self.subTest(ref):
                letters = special_cells.plan_letters((B / plan).read_text(encoding='utf-8', errors='replace'))
                agree, disagree, unreadable = marks.check_typed_board(replay93.frame_of(B / ref), letters)
                self.assertEqual(disagree, [])
                self.assertEqual(len(agree) + len(unreadable), 30)
                self.assertGreaterEqual(len(agree), 16)   # round 2: the limits 0.85 and 900 pixels; 20 for burn, 30 for grid

    def test_the_flame_cells_of_the_burn_columns_are_unreadable_not_wrong(self):
        _, _, unreadable = marks.check_typed_board(replay93.frame_of(B / 'cd390.ref.raw'), {})
        self.assertTrue({(0, y) for y in range(5)} | {(5, y) for y in range(5)} <= set(unreadable))

    def test_a_wrong_typed_letter_on_a_readable_cell_refuses(self):
        text = (B / 'm375.plan').read_text(encoding='utf-8', errors='replace')
        frame = replay93.frame_of(B / 'cd375.ref.raw')
        self.assertIn('plan board agrees', drag.overlay_board_check(frame, text))
        agree, _, _ = marks.check_typed_board(frame, special_cells.plan_letters(text))
        x, y = agree[0]
        row = re.search(rf'^\[TOS\] BOARD_ROW{y}=(.*)$', text, re.M)
        cells = row[1].split(',')
        cells[x] = 'Light' if cells[x] != 'Light' else 'Dark'
        wrong = text.replace(row[0], f'[TOS] BOARD_ROW{y}=' + ','.join(cells))
        with self.assertRaises(drag.GuardRefusal) as caught:
            drag.overlay_board_check(frame, wrong)
        self.assertIn(f'{x},{y}', str(caught.exception))

    def test_a_plan_without_a_board_refuses(self):
        with self.assertRaises(drag.GuardRefusal):
            drag.overlay_board_check(replay93.frame_of(B / 'cd375.ref.raw'), '[TOS] PATH=0,0 0,1')


@unittest.skipUnless(HAVE and replay93.REVIEW is not None and (replay93.REVIEW / 'labels.csv').is_file(), 'the recordings of 2026-12-16 or the review store are not on this machine')
class GateWithTheFlag(unittest.TestCase):
    """PreTouch with overlay=NAME and the cells of the route and first batch: the reader's flags on the cells that the overlay hides (frost `Fire#`, burn `Wood%$`, grid `Dark+&`)."""
    @classmethod
    def setUpClass(cls):
        import os
        cls.old_data, cls.old_inspect = os.environ.get('TOS_CELLS_DATA'), special_cells.inspect
        replay93.use_main_classifier()

    @classmethod
    def tearDownClass(cls):
        import os
        special_cells.inspect = cls.old_inspect
        if cls.old_data is None:
            os.environ.pop('TOS_CELLS_DATA', None)
        else:
            os.environ['TOS_CELLS_DATA'] = cls.old_data

    def run_gate(self, move, overlay):
        ref = f'cd{move[1:]}.ref.raw'
        text = (B / f'{move}.plan').read_text(encoding='utf-8', errors='replace')
        keep = drag.overlay_compare_cells(text, drag.route(text))
        return replay93.gate('gods-night/b', move, ref, lives_of(ref, f'{move}.plan')[:2], overlay=overlay, overlay_keep=keep)

    def test_the_burn_board_m390_passes_with_the_flag_and_was_refused_without(self):
        """m390 (灼熱地型): the reader flags only cells of columns 0 and 5, off the route and the first batch. Before: 'Unknown or special rune without a user answer'."""
        first, lives, pre = self.run_gate('m390', 'burn')
        self.assertEqual((first, set(lives)), ('ok', {'ok'}))
        note = next(n for n in pre.notes if 'overlay burn recognised on the frame' in n)
        self.assertRegex(note, r'flagged cells taken for the overlay: .*\d,\d:\S+')   # review 93 round 1 (M): each accepted flag is named
        first, _, _ = replay93.gate('gods-night/b', 'm390', 'cd390.ref.raw', [])
        self.assertIn('Unknown or special rune without a user answer', first)

    def test_a_reader_flag_on_a_route_or_first_batch_cell_is_refused_and_named_unless_a_picture_test_excludes_the_state(self):
        """Round 2 (commander, strict): m368 (結界地型): ten kept cells are flagged by the reader (3,0 Heart+, 5,0 Dark+& ...) and every one is read by the picture as the plan letter; the flag may
        be a state that state_kinds does not know, so the move was refused and the cells and flags named. Work order 104: a `+` flag is taken for the overlay when the glass-shield rim score shows a
        plain cell (3,0 0.43, 5,3 0.32 ...: real shields 0.59 to 1.00), so those cells are no longer named; the curse flag `&` (5,0 and 5,4) has no picture test and keeps the refusal, and a
        label without a state letter (4,0 `Light` on the reference) is named too."""
        first, lives, _ = self.run_gate('m368', 'grid')
        self.assertTrue(first.startswith('Overlay grid: the reader flags a cell of the route or of the first batch:'), first)
        self.assertIn('5,0 flag Dark+&', first)
        self.assertIn('5,4 flag Dark+&', first)
        self.assertIn('flag &', first)
        self.assertNotIn('3,0 flag', first)   # the shield rim score of 3,0 is 0.43: plain
        self.assertNotIn('5,3 flag', first)
        self.assertIn('HAND', first)
        self.assertTrue(all(t.startswith('Overlay grid: the reader flags a cell') and '5,0 flag Dark+&' in t for t in lives), lives)

    def test_a_flagged_cell_on_the_route_that_the_overlay_hides_is_still_refused(self):
        """m391 (burn: 0,2 0,3 5,3 are on the route and unreadable by the hue and by the symbol) and m376 (frost: 0,3 is pale under the haze: neither reader names it): no answer, no pass.
        Work order 104: m375's 5,2 and 3,3 (hidden for the hue vote) are read by the SYMBOL now (test_wo104_overlay), so m375 no longer belongs here."""
        for move, overlay, cell in (('m391', 'burn', '0,2'), ('m376', 'frost', '0,3')):
            with self.subTest(move):
                first, lives, _ = self.run_gate(move, overlay)
                self.assertTrue(first.startswith(f'Overlay {overlay}: a cell of the route or of the first batch that the overlay hides') and cell in first, first)

    def test_a_hidden_route_cell_without_a_reader_flag_is_refused_too(self):
        """Review 93 round 1 (H): the solver reader names a plain WRONG colour on hidden frost cells without a flag, so only the flagged ones were looked at. Now every cell of the route and of
        the first batch must be read by the picture; here the reader flags NOTHING (an injected inspector) and the hidden cells still refuse."""
        text = (B / 'm391.plan').read_text(encoding='utf-8', errors='replace')   # work order 104: m375's hidden cells read by the symbol now; m391's lie under the flames
        keep = drag.overlay_compare_cells(text, drag.route(text))
        frame = replay93.frame_of(B / 'cd391.ref.raw')
        pre = special_cells.PreTouch(None, review=Path('.'), route=drag.route(text), plan_text=text, inspector=lambda f, timeout=10, detail=False: [], badger=lambda f: type('B', (), {'accepted': {}, 'refused': {}, 'unsure': {}})(),
                                     overlay='burn', overlay_keep=keep)
        pre.reference = frame
        pre._flagged = []   # the reader flags nothing; m391 holds glass shields, whose own rule comes earlier in known_marks, so the overlay step is called alone
        with self.assertRaises(special_cells.Refused) as caught:
            pre._overlay_cells(frame, set(), marks.Marks(None, None, set()), type('Seen', (), {'cells': {}})())
        self.assertIn('Overlay burn: a cell of the route or of the first batch that the overlay hides', str(caught.exception))
        self.assertIn('not readable', str(caught.exception))
        import overlay_read
        read_ok = overlay_read.check_typed_board(frame, special_cells.plan_letters(text))
        hidden = sorted(c for c in keep if c in set(read_ok[2]) | set(read_ok[3]))
        self.assertTrue(hidden)
        with self.assertRaises(drag.GuardRefusal) as caught:
            drag.overlay_board_check(frame, text, keep)
        self.assertIn('hidden by the overlay', str(caught.exception))
        self.assertIn(f'{hidden[0][0]},{hidden[0][1]}', str(caught.exception))

    def test_a_real_state_under_the_overlay_is_not_taken_for_an_artefact(self):
        """Review 93 round 1 (M): m390 (burn), cell 0,0 flagged by the reader. When the state recogniser is confident there (a glass shield, frozen ...) the cell keeps its own rule."""
        text = (B / 'm390.plan').read_text(encoding='utf-8', errors='replace')
        keep = drag.overlay_compare_cells(text, drag.route(text))
        frame = replay93.frame_of(B / 'cd390.ref.raw')
        pre = special_cells.PreTouch(None, review=Path('.'), route=drag.route(text), plan_text=text, overlay='burn', overlay_keep=keep)
        pre._flagged = [(0, 0, 'Dark$'), (0, 1, 'Light$')]
        found = marks.Marks(None, None, set())
        State = type('State', (), {'confident': True, 'state': 'frozen'})
        seen = type('Seen', (), {'cells': {(0, 0): [State()]}})()
        self.assertEqual(pre._overlay_cells(frame, {(0, 0), (0, 1)}, found, seen), {(0, 1)})   # 0,1 is an artefact; 0,0 is a recognised state and stays unexplained
        none = type('Seen', (), {'cells': {}})()
        self.assertEqual(pre._overlay_cells(frame, {(0, 0), (0, 1)}, found, none), {(0, 0), (0, 1)})

    def test_the_wrong_overlay_name_changes_nothing(self):
        first, lives, _ = self.run_gate('m390', 'frost')
        self.assertIn('Unknown or special rune without a user answer', first)


if __name__ == '__main__':
    unittest.main()
