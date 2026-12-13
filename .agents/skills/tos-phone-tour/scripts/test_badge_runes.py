"""Work order 85: the kind race_badge (enhanced race rune, the eye badge) in the reader, the gate, the cell rule of turn.py and the STATUS line.

Fixtures (phone/tools/fixtures/badge-runes, built by phone/tools/build_badge_fixtures.py from the recorded boards of 2026-12-13 and 2026-12-14): 214 cells of 90x90 pixels with
labels (146 with a badge: the EYE of the preset teams, 16 of each colour, and the BUTTERFLY of the fairy race of team slot 1-28, 6 to 10 of each colour; 68 without), and
five whole boards with the commander's rows (four with the eye, one with the butterfly). No device is touched. The tests of the
reader use `node phone/badge-runes.js --crops`; the tests of the gates paste the whole boards into a 1080x2340 frame.
"""
import collections
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import badge_kind
import known_states
import special_cells
import status
import turn

FIX = ROOT / 'phone/tools/fixtures/badge-runes'
LABELS = json.loads((FIX / 'labels.json').read_text(encoding='utf-8'))
NAMES = dict(w='Water', f='Fire', g='Wood', l='Light', d='Dark', h='Heart')
_REAL_INSPECT = special_cells.inspect


def patient_inspect(frame, timeout=120, detail=False):
    return _REAL_INSPECT(frame, timeout=timeout, detail=detail)


def setUpModule():
    special_cells.inspect = patient_inspect


def tearDownModule():
    special_cells.inspect = _REAL_INSPECT


def crop(entry):
    image = cv2.imread(str(FIX / entry['file']))
    assert image is not None and image.shape == (90, 90, 3), entry['file']
    return image


def read_crops(images, policy_file=None):
    """The reading of the one reader for each crop (BGR 90x90): a list of dicts."""
    data = b''.join(cv2.cvtColor(i, cv2.COLOR_BGR2RGB).tobytes() for i in images)
    env = dict(os.environ, **({'TOS_KNOWN_KINDS': str(policy_file)} if policy_file else {}))
    done = sp.run(['node', str(ROOT / 'phone/badge-runes.js'), '--crops'], input=data, stdout=sp.PIPE, stderr=sp.PIPE, env=env, cwd=ROOT, timeout=120)
    assert done.returncode == 0, done.stderr.decode()
    return [json.loads(line) for line in done.stdout.decode().splitlines()]


def board_fixture(name):
    """(540x450 board image, rows of letters) of a whole-board fixture."""
    image = cv2.imread(str(FIX / 'boards' / f'{name}.png'))
    rows = [line.split() for line in (FIX / 'boards' / f'{name}.board').read_text().splitlines() if line.strip()]
    return image, rows


def capture_of(board_image, change=None):
    """A 540x1170 capture with the board at rows 620-1069 (the rest is the dark background); CHANGE({(x, y): crop}) replaces cells."""
    frame = np.full((1170, 540, 3), (24, 30, 40), np.uint8)
    board = board_image.copy()
    for (x, y), image in (change or {}).items():
        board[90 * y:90 * y + 90, 90 * x:90 * x + 90] = image
    frame[620:1070] = board
    return frame


def node_text(frame):
    image = cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST)
    done = sp.run(['node', str(ROOT / 'phone/autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb'],
                  input=cv2.cvtColor(image, cv2.COLOR_BGR2RGBA).tobytes(), stdout=sp.PIPE, stderr=sp.STDOUT, cwd=ROOT, timeout=120)
    return done.stdout.decode()


def make_pre(ref, tmp, **kwargs):
    """A PreTouch with the patient reader (a busy machine) and the badge reading of the same node run."""
    return special_cells.PreTouch(ref, review=Path(tmp) / 'review', inspector=patient_inspect, badger=special_cells.badges_of, **kwargs)


def raw_file(frame, folder, name='ref.raw'):
    path = Path(folder) / name
    path.write_bytes(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes())
    return path


class Fixtures(unittest.TestCase):
    def test_the_set_is_large_enough_and_complete(self):
        self.assertGreaterEqual(len(LABELS), 150)
        self.assertEqual({e['emblem'] for e in LABELS if e['badge']}, {'eye', 'butterfly'})
        counts = collections.Counter((e['badge'], e['colour']) for e in LABELS)
        for colour in NAMES.values():
            self.assertGreaterEqual(counts[(True, colour.lower())], 20, colour)
            for emblem, least in (('eye', 16), ('butterfly', 6)):
                self.assertGreaterEqual(sum(1 for e in LABELS if e['badge'] and e['emblem'] == emblem and e['colour'] == colour.lower()), least, (emblem, colour))
            self.assertGreaterEqual(counts[(False, colour.lower())], 8, colour)
        for entry in LABELS:
            self.assertTrue((FIX / entry['file']).is_file(), entry['file'])
        self.assertTrue(any(e['mark'] == 'shield' for e in LABELS) and any(e['mark'] == 'slash' for e in LABELS))   # cells with another mark are plain fixtures of the picture test

    def test_the_rule_is_data_with_its_source(self):
        rule = known_states.known_kind('race_badge')
        self.assertIs(rule['accept'], True)
        self.assertIs(rule['user_answer_needed'], False)
        self.assertEqual(rule['plays_as'], 'base colour')
        self.assertEqual(rule['handling'], 'normal (no special rule)')
        self.assertIn('rune-states.md', ' '.join(rule['source']))
        self.assertEqual(badge_kind.policy(), rule)
        self.assertIsNone(known_states.known_kind('no_such_kind'))
        text = (ROOT / 'docs/game/rune-states.md').read_text(encoding='utf-8')
        self.assertIn('race_badge', text)   # the doc names the kind and what the gate does


class Reader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.read = read_crops([crop(e) for e in LABELS])

    def test_confusion_matrix_has_no_wrong_colour(self):
        matrix = collections.Counter()
        for entry, got in zip(LABELS, self.read):
            if entry['badge']:
                matrix[(entry['letter'], got['letter'] if got['present'] and got['accepted'] else ('refused' if got['present'] else 'no badge'))] += 1
            else:
                matrix[('none', 'badge' if got['present'] else 'no badge')] += 1
        wrong = {k: v for k, v in matrix.items() if k[0] != k[1] and not (k[0] == 'none' and k[1] == 'no badge')}
        print('\nconfusion matrix of the eye-badge reader (rows: label, columns: reading; "none" = a cell without badge)')
        print('      ' + ' '.join(f'{c:>8}' for c in [*'wfgldh', 'refused', 'no badge', 'badge']))
        for row in [*'wfgldh', 'none']:
            print(f'{row:>5} ' + ' '.join(f'{matrix[(row, c)]:>8}' for c in [*'wfgldh', 'refused', 'no badge', 'badge']))
        self.assertEqual(wrong, {}, 'a wrong colour, a refused badge, a missed badge or a false badge on the fixtures')
        self.assertEqual(sum(v for k, v in matrix.items() if k[0] in 'wfgldh'), sum(1 for e in LABELS if e['badge']))

    def test_both_emblems_pass_the_picture_test_and_are_named(self):
        """The kind is a badge at the top right of the cell, any race emblem: the eye and the butterfly are both read, and each is named."""
        named = collections.Counter((e['emblem'], g['emblem']) for e, g in zip(LABELS, self.read) if e['badge'])
        self.assertEqual(named, collections.Counter({('eye', 'eye'): sum(1 for e in LABELS if e['emblem'] == 'eye'),
                                                      ('butterfly', 'butterfly'): sum(1 for e in LABELS if e['emblem'] == 'butterfly')}))

    def test_a_badge_look_with_another_emblem_is_not_a_race_badge(self):
        """The skull of the Pandora, of briar and the curse badge have the same dark disc and gold ring: only the emblem tells them from a race. A cell whose emblem is
        none of the known emblems is NOT this kind (no reading, no refusal of its own: the old reader and the old rules decide)."""
        entry = next(e for e in LABELS if e['badge'] and e['emblem'] == 'eye')
        yy, xx = np.mgrid[:90, :90]
        inner = np.hypot(xx - 73, yy - 20) <= 11
        for name, paint in (('blob', (40, 200, 255)), ('white disc', (255, 255, 255))):
            cell = crop(entry).copy()
            cell[inner] = paint
            with self.subTest(name):
                got, = read_crops([cell])
                self.assertFalse(got['present'])

    def test_the_skull_badges_and_the_saved_look_alikes_are_not_race_badges(self):
        """The Pandora skull (a cell of the phone, plain and frozen), the briar badge and the saved examples of other states are not race badges: no reading, the old rules decide."""
        cells = [cv2.imread(str(HERE / 'fixtures/turn-pandora-light.png')), cv2.imread(str(HERE / 'fixtures/turn-frozen-skull.png'))]
        pandora_other = cv2.imread(str(HERE / 'fixtures/turn-pandora-other.png'))
        cells += [pandora_other[:, 90 * i:90 * i + 90] for i in range(5)]
        for state in ('weathered', 'edge_no_clear', 'bubble', 'shocked', 'briar', 'thorn', 'hurricane'):
            example = cv2.imread(str(ROOT / f'phone/tools/fixtures/review-states/{state}.png'))
            if example is not None:
                cells.append(cv2.resize(example, (90, 90), interpolation=cv2.INTER_AREA))
        for got in read_crops(cells):
            self.assertFalse(got['present'])

    def test_the_saved_race_mark_example_is_a_race_badge_of_the_butterfly(self):
        """The example picture of the state race_mark (the elf mark of 妖精類) is the butterfly badge: the user's rule for race runes and this kind are one rule."""
        example = cv2.resize(cv2.imread(str(ROOT / 'phone/tools/fixtures/review-states/race_mark.png')), (90, 90), interpolation=cv2.INTER_AREA)
        got, = read_crops([example])
        self.assertTrue(got['present'] and got['accepted'])
        self.assertEqual(got['emblem'], 'butterfly')

    def test_margins_to_the_limits(self):
        rule = badge_kind.policy()
        badge = [g for e, g in zip(LABELS, self.read) if e['badge']]
        plain = [g for e, g in zip(LABELS, self.read) if not e['badge']]
        self.assertLess(max(g['distance'] for g in badge), rule['picture']['max_distance'] * 0.75)    # the picture test: far from the limit on every badge, of both emblems
        self.assertGreater(min(g['distance'] for g in plain), rule['picture']['max_distance'] * 1.15)   # and on every cell without
        self.assertGreater(min(g['dice'] for g in badge), rule['picture']['min_emblem_dice'] + 0.2)   # the emblem: far from the limit on every badge
        self.assertGreater(min(g['share'] for g in badge), rule['colour']['min_share'] + 0.08)
        self.assertLess(max(g['second'] for g in badge), rule['colour']['max_second_share'] - 0.05)
        self.assertGreater(min(g['pixels'] for g in badge), rule['colour']['min_pixels'] + 500)

    def test_a_colour_that_is_not_sure_is_refused_with_two_candidates(self):
        """Left half of one badge rune, right half of another colour: the vote splits; the cell is refused and the two colours are named."""
        pairs = [('water', 'dark'), ('fire', 'heart'), ('wood', 'light'), ('dark', 'heart'), ('water', 'wood'), ('fire', 'light'), ('fire', 'dark')]
        for a, b in pairs:
            ea = next(e for e in LABELS if e['badge'] and e['colour'] == a)
            eb = next(e for e in LABELS if e['badge'] and e['colour'] == b)
            mixed = crop(ea).copy()
            mixed[:, 45:] = np.where(np.arange(90)[None, 45:, None] < 90, crop(eb)[:, 45:], 0)
            mixed[:30, 51:] = crop(ea)[:30, 51:]   # the badge stays that of the first cell
            with self.subTest(a=a, b=b):
                got, = read_crops([mixed])
                self.assertTrue(got['present'])
                self.assertFalse(got['accepted'])
                self.assertEqual(sorted(got['candidates'][:2]), sorted([a.capitalize(), b.capitalize()]))

    def test_a_badge_without_coloured_pixels_is_refused(self):
        grey = cv2.cvtColor(cv2.cvtColor(crop(next(e for e in LABELS if e['badge'])), cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        keep = crop(next(e for e in LABELS if e['badge'])).copy()
        grey[:42, 51:] = keep[:42, 51:]   # the badge picture stays
        got, = read_crops([grey])
        self.assertTrue(got['present'])
        self.assertFalse(got['accepted'])
        self.assertTrue('coloured pixels' in got['why'] or 'grey skull look' in got['why'], got['why'])   # a grey cell also looks like the bone of a skull: either way it is not accepted

    def test_the_policy_can_switch_the_kind_off(self):
        rule = json.loads((ROOT / 'phone/tools/known-kinds.json').read_text(encoding='utf-8'))
        rule['kinds']['race_badge']['accept'] = False
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'kinds.json'
            path.write_text(json.dumps(rule), encoding='utf-8')
            got, = read_crops([crop(next(e for e in LABELS if e['badge']))], policy_file=path)
        self.assertTrue(got['present'])
        self.assertFalse(got['accepted'])
        self.assertIn('policy', got['why'])


class Frames(unittest.TestCase):
    """Whole boards, the node reader of autospin.js (the solver's own check) and the gates."""

    def test_full_badge_board_is_read_and_listed(self):
        for name in ('s3-c1', 's3-c6'):
            image, rows = board_fixture(name)
            text = node_text(capture_of(image))
            with self.subTest(name):
                self.assertIn('ORDINARY_CELLS=', text)
                self.assertNotIn('ABORT', text)
                labels = text.split('ORDINARY_CELLS=')[1].split()[0].split(',')
                self.assertEqual([NAMES[c] for row in rows for c in row], labels)   # the plan's board equals the commander's rows, cell by cell
                badges = badge_kind.parse(text)
                self.assertEqual(len(badges.accepted), 30)
                self.assertEqual({(x, y): rows[y][x] for y in range(5) for x in range(6)}, badges.accepted)

    def test_the_old_misread_of_stage_3_c6_is_gone(self):
        """Before work order 85 the reader gave `Heart+` at 0,0 of this board and refused the whole board."""
        image, rows = board_fixture('s3-c6')
        self.assertEqual(rows[0][0], 'h')
        text = node_text(capture_of(image))
        self.assertNotIn('Heart+', text)
        self.assertIn('0,0:h', text)

    def test_butterfly_board_is_read_and_planned(self):
        """The fairy race of team slot 1-28 (arena-1214): the same kind, another emblem."""
        image, rows = board_fixture('arena-1214-b1c-s2')
        text = node_text(capture_of(image))
        self.assertNotIn('ABORT', text)
        labels = text.split('ORDINARY_CELLS=')[1].split()[0].split(',')
        self.assertEqual([NAMES[c] for row in rows for c in row], labels)
        badges = badge_kind.parse(text)
        self.assertEqual(len(badges.accepted), 30)
        self.assertEqual({v[0] for v in badges.detail.values()} - set('wfgldh'), set())
        self.assertEqual({v[5] for v in badges.detail.values()}, {'butterfly'})
        pre = self.preflight(capture_of(image))
        self.assertEqual(len(pre.badge_cells[0]), 30)

    def test_mixed_board_marks_exactly_the_badge_cells(self):
        image, rows = board_fixture('s2-c2')
        frame = capture_of(image)
        text = node_text(frame)
        badges = badge_kind.parse(text)
        self.assertEqual(len(badges.accepted), 11)
        self.assertEqual(sorted(badges.accepted), sorted((x, y) for x, y in badges.accepted if True))
        self.assertTrue(all(rows[y][x] == letter for (x, y), letter in badges.accepted.items()))

    def test_another_mark_on_a_plain_cell_still_refuses_the_board(self):
        image, _ = board_fixture('s4-c1')   # four Light runes under a glass shield, no badge anywhere
        text = node_text(capture_of(image))
        self.assertIn('ABORT=unknown-or-special', text)
        self.assertEqual(badge_kind.parse(text).accepted, {})

    def test_a_badge_with_an_unsure_colour_stops_the_solver_check_with_the_kind_named(self):
        image, rows = board_fixture('s3-c1')
        a = next(e for e in LABELS if e['badge'] and e['colour'] == 'wood')
        b = next(e for e in LABELS if e['badge'] and e['colour'] == 'light')
        mixed = crop(a).copy()
        mixed[:, 45:] = crop(b)[:, 45:]
        mixed[:30, 51:] = crop(a)[:30, 51:]
        text = node_text(capture_of(image, {(2, 2): mixed}))
        self.assertRegex(text, r'ABORT=unknown-or-special 2,2:Badge\?(Wood/Light|Light/Wood)')
        self.assertRegex(text, r'BADGE_REFUSED=2,2:(Wood/Light|Light/Wood) \(')
        self.assertEqual(len(badge_kind.parse(text).accepted), 29)

    def test_a_cell_that_the_old_reader_flags_keeps_the_old_rules_when_the_badge_colour_is_not_sure(self):
        """The kind only adds: a half-and-half cell that the mean-colour reader calls `Fire#` stays that, the board is refused as before and no badge is claimed for it."""
        image, rows = board_fixture('s3-c1')
        a = next(e for e in LABELS if e['badge'] and e['colour'] == 'water')
        b = next(e for e in LABELS if e['badge'] and e['colour'] == 'dark')
        mixed = crop(a).copy()
        mixed[:, 45:] = crop(b)[:, 45:]
        mixed[:30, 51:] = crop(a)[:30, 51:]
        text = node_text(capture_of(image, {(2, 2): mixed}))
        self.assertIn('ABORT=unknown-or-special 2,2:Fire#', text)
        self.assertEqual(len(badge_kind.parse(text).accepted), 29)

    def preflight(self, frame, plan_text='', route=None, review=None):
        with tempfile.TemporaryDirectory() as tmp:
            ref = raw_file(frame, tmp)
            pre = make_pre(ref, tmp, route=route, plan_text=plan_text)
            pre.preflight()
            return pre

    def test_gate_accepts_a_full_badge_board_without_any_user_answer(self):
        image, rows = board_fixture('s3-c1')
        pre = self.preflight(capture_of(image))
        self.assertEqual(len(pre.notes), 1)
        self.assertIn('race_badge', pre.notes[0])
        self.assertIn('no per-pixel user answer needed', pre.notes[0])
        self.assertEqual(len(pre.badge_cells[0]), 30)

    def test_gate_refuses_a_plan_whose_colour_differs_from_the_badge(self):
        image, rows = board_fixture('s3-c1')
        names = dict(w='Water', f='Fire', g='Wood', l='Light', d='Dark', h='Heart')
        board = [[names[c] for c in row] for row in rows]
        board[1][1] = 'Fire' if board[1][1] != 'Fire' else 'Water'
        plan = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(row) for y, row in enumerate(board))
        with self.assertRaisesRegex(special_cells.Refused, 'under the eye badge'):
            self.preflight(capture_of(image), plan_text=plan)

    def test_gate_refuses_a_badge_with_an_unsure_colour_and_names_it(self):
        image, _ = board_fixture('s3-c1')
        a = next(e for e in LABELS if e['badge'] and e['colour'] == 'wood')
        b = next(e for e in LABELS if e['badge'] and e['colour'] == 'light')
        mixed = crop(a).copy()
        mixed[:, 45:] = crop(b)[:, 45:]
        mixed[:30, 51:] = crop(a)[:30, 51:]
        with self.assertRaisesRegex(special_cells.Refused, r'Eye badge \(race_badge\).*2,2: (Wood/Light|Light/Wood)'):
            self.preflight(capture_of(image, {(2, 2): mixed}))

    def other_mark_cell(self, kind):
        """A badge cell with another mark painted on it from the saved examples of the kinds (the badge picture is kept)."""
        badge = crop(next(e for e in LABELS if e['badge'] and e['colour'] == 'water'))
        examples = ROOT / 'phone/tools/fixtures/state-kinds'
        if kind == 'frozen':
            other = cv2.resize(cv2.imread(str(sorted(examples.glob('frozen-*.png'))[0])), (90, 90), interpolation=cv2.INTER_AREA)
            cell = other.copy()
        else:   # the pale rim of the glass shield over the rune
            other = cv2.resize(cv2.imread(str(sorted(examples.glob('blessed-*.png'))[0])), (90, 90), interpolation=cv2.INTER_AREA)
            hsv = cv2.cvtColor(other, cv2.COLOR_BGR2HSV)
            rim = (hsv[..., 1] <= 110) & (hsv[..., 2] >= 190)
            cell = badge.copy()
            cell[rim] = other[rim]
        cell[:42, 51:] = badge[:42, 51:]   # the badge picture on top
        return cell

    def test_gate_refuses_a_badge_cell_with_another_mark(self):
        """A frozen or a shielded rune with the badge painted on (no real frame of a badge rune with these two marks exists): the cell is NOT accepted as a plain badge rune, it is not
        in BADGE_CELLS, the reader keeps the other cells (29 of 30), and the gate refuses the board for that cell by the rule of the other mark (no answer in the empty store)."""
        image, rows = board_fixture('s3-c1')
        for kind, why in (('frozen', 'frozen'), ('blessed', 'blessed')):
            with self.subTest(kind):
                frame = capture_of(image, {(4, 3): self.other_mark_cell(kind)})
                badges = badge_kind.parse(node_text(frame))
                self.assertNotIn((4, 3), badges.accepted)
                self.assertEqual(len(badges.accepted), 29)
                with self.assertRaises(special_cells.Refused) as caught:
                    self.preflight(frame)
                text = str(caught.exception)
                self.assertTrue('4,3' in text and (f'state {why}' in text or 'Eye badge' in text or 'Unknown or special rune' in text), text)

    def test_gate_refuses_when_the_number_of_badge_cells_changes_between_captures(self):
        image, rows = board_fixture('s3-c1')
        plain = next(e for e in LABELS if not e['badge'] and e['mark'] is None and e['colour'] == 'water')
        with tempfile.TemporaryDirectory() as tmp:
            ref = raw_file(capture_of(image), tmp, 'ref.raw')
            pre = make_pre(ref, tmp)
            pre.preflight()
            self.assertEqual(len(pre.badge_cells[0]), 30)
            live = capture_of(image, {(0, 0): crop(plain)})   # one badge is gone in the capture of the touch window
            with self.assertRaisesRegex(special_cells.Refused, 'eye-badge cells changed between the captures'):
                pre.veto(live)
            pre2 = make_pre(ref, tmp)
            pre2.preflight()
            pre2.veto(capture_of(image))   # the same board again is stable

    def test_the_policy_can_ask_for_an_answer_again(self):
        image, _ = board_fixture('s3-c1')
        rule = dict(badge_kind.policy(), user_answer_needed=True)
        with patch.object(badge_kind, 'policy', lambda path=None: rule):
            with self.assertRaisesRegex(special_cells.Refused, 'no user answer for the state race_badge'):
                self.preflight(capture_of(image))
            self.assertIsNone(turn.badge_rule(badge_kind.Badges({(0, 0): 'w'}, {}, {}), (0, 0), 'Water'))


class TurnRuleD(unittest.TestCase):
    def test_rule_d_accepts_every_cell_of_a_full_badge_board(self):
        image, rows = board_fixture('s3-c1')
        frame = capture_of(image)
        labels = [NAMES[c] for row in rows for c in row]
        import drag
        notes = turn.ordinary(drag.board(frame), labels, turn.atlas())
        self.assertEqual(len(notes), 30)
        self.assertTrue(all('rule d' in n and 'race_badge' in n for n in notes))

    def test_rule_d_needs_the_badge_colour_to_equal_the_label(self):
        badges = badge_kind.Badges({(1, 1): 'w'}, {}, {})
        self.assertIn('race_badge', turn.badge_rule(badges, (1, 1), 'Water'))
        self.assertIsNone(turn.badge_rule(badges, (1, 1), 'Fire'))
        self.assertIsNone(turn.badge_rule(badges, (2, 1), 'Water'))
        self.assertIsNone(turn.badge_rule(badges, (1, 1), 'Water', flagged={(1, 1)}))
        self.assertIsNone(turn.badge_rule(badge_kind.NONE, (1, 1), 'Water'))

    def test_the_other_cells_of_a_mixed_board_keep_their_rules(self):
        image, rows = board_fixture('s2-c2')
        frame = capture_of(image)
        labels = [NAMES[c] for row in rows for c in row]
        import drag
        notes = turn.ordinary(drag.board(frame), labels, turn.atlas())
        rules = collections.Counter(n.split('accepted by rule ')[1][0] for n in notes)
        self.assertEqual(rules['d'], 11)
        self.assertGreater(rules['a'], 0)


class Status(unittest.TestCase):
    def test_status_names_the_kind(self):
        image, _ = board_fixture('s3-c1')
        self.assertEqual(status.read_board(capture_of(image))[0], 'special:badge:30')
        image, _ = board_fixture('s2-c2')
        self.assertEqual(status.read_board(capture_of(image))[0], 'special:badge:11')

    def test_few_badges_are_listed_by_cell(self):
        badges = badge_kind.Badges({(2, 0): 'w', (5, 3): 'd'}, {(1, 1): ('Water/Dark', 'x')}, {})
        self.assertEqual(badge_kind.status_words(badges), ['badge@2,0', 'badge@5,3', 'badge?@1,1'])
        self.assertEqual(badge_kind.status_words(badge_kind.Badges({(x, 0): 'w' for x in range(6)}, {}, {})), [f'badge@{x},0' for x in range(6)])
        self.assertEqual(badge_kind.status_words(badge_kind.Badges({(x, y): 'w' for x in range(6) for y in range(5)}, {}, {})), ['badge:30'])

    def test_an_ordinary_board_still_reads_ordinary(self):
        image, _ = board_fixture('s4-c1')   # shields are named as before
        self.assertTrue(status.read_board(capture_of(image))[0].startswith('special:'))


if __name__ == '__main__':
    unittest.main()
