"""Work order 90, item 1: the outline of a shape shield that the team ignores is played as an ordinary board. Tests on the six recorded sends of 2026-12-15 (the order counts five)
and negative tests (a team without the fact, an outline with a shocked rune, a cell that cannot be read, a border that the evidence does not cover). No device."""
import copy
import json
import re
import subprocess as sp
import tempfile
import functools
import unittest
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

import defender
import drag
import outline_play as op
import special_cells
import spin_one
import team_profile
import turn

HERE = Path(__file__).resolve().parent
FX = HERE / 'fixtures' / 'wo90' / 'outline'
PHONE = HERE.parents[3] / 'phone'
MANIFEST = json.loads((FX / 'manifest.json').read_text(encoding='utf-8'))
NAMES = ['b3w2', 'b4w2', 'b6w1', 'b7w1', 'b8w1', 'b9w1']
# what the outline reader says on the reference frame (replay of arena-1215/cmd): the first two and b7w1 are closed outlines, the others partial or ambiguous
SEEN = dict(b3w2='complete', b4w2='complete', b6w1='uncertain', b7w1='complete', b8w1='uncertain', b9w1='uncertain')
LETTER = dict(w='Water', f='Fire', g='Wood', l='Light', d='Dark', h='Heart')
PROFILE = team_profile.load(team_profile.path_of('1-28'))


def without_shape_grey_b(test):
    """Work order 114: the greyed STRICT shape plate (木法沙) has a template now (shape_grey_b). The tests that pin the path of an UNKNOWN icon with a name read the same frames with
    that template taken out (defender_eval.without): the path is still there for another icon that no template names."""
    @functools.wraps(test)
    def run(*args, **kwargs):
        import defender_eval
        with defender_eval.without({'shape_grey_b'}):
            return test(*args, **kwargs)
    return run


def frame(name):
    return cv2.imread(str(FX / f'{name}.png'))


def plan(name):
    return (FX / f'{name}.plan.txt').read_text(encoding='utf-8')


def path_of(text):
    return [tuple(map(int, p.split(','))) for p in re.search(r'^\[TOS\] PATH=(.*)$', text, re.M)[1].split()]


def board_of(name):
    rows = [r.split() for r in (FX / f'{name}.board').read_text(encoding='utf-8').split('\n') if r.strip()]
    return [LETTER[c] for row in rows for c in row]


def node(name_or_frame, *flags):
    image = frame(name_or_frame) if isinstance(name_or_frame, str) else name_or_frame
    rgba = cv2.cvtColor(cv2.resize(image, (1080, 2340), interpolation=cv2.INTER_NEAREST), cv2.COLOR_BGR2RGBA).tobytes()
    run = sp.run(['node', str(PHONE / 'autospin.js'), *flags], input=rgba, stdout=sp.PIPE, stderr=sp.STDOUT, check=False)
    return run.stdout.decode('utf-8', 'replace')


def decision(name, defender_name=None, profile=PROFILE):
    image = frame(name)
    d, why = op.decide(profile, True, defender.read(image), defender_name, image)
    return d, why


class NodeReader(unittest.TestCase):
    def test_without_the_flag_the_reader_stops_on_every_recorded_outline_as_before(self):
        for name in NAMES:
            text = node(name, '--turn-frame', '--dry', '--inspect-cells')
            self.assertRegex(text, r'\[TOS\] ABORT=puzzle_outline cells=\d', name)   # issue #132: the gold borders too (uncertain before); the decision of the profile below keeps its word for them
            self.assertNotIn('ORDINARY_CELLS', text, name)

    def test_with_the_flag_it_reads_all_30_cells_and_they_are_the_cells_the_commander_typed(self):
        for name in NAMES:
            text = node(name, '--turn-frame', '--dry', '--inspect-cells', '--outline-ignored')
            self.assertIn(f'[TOS] OUTLINE_SEEN={SEEN[name]}', text, name)
            self.assertNotIn('ABORT', text, name)
            cells = re.search(r'^\[TOS\] ORDINARY_CELLS=(\S+)$', text, re.M)[1].split(',')
            self.assertEqual(cells, board_of(name), name)
            self.assertEqual(text.count('BADGE_CELLS=0,0'), 1, name)   # all 30 cells are accepted eye badges (the badge reader sees through the border)
            self.assertNotIn('BADGE_REFUSED', text, name)

    def test_the_plan_of_the_tool_is_the_move_that_the_commander_sent(self):
        """Replay: the six moves that were sent by hand: the same start, route and combos from the board that the tool read itself (flags: the side mark of 6 combos, the route limit 32)."""
        for name in NAMES:
            text = node(name, '--spin-frame', '--dry', '--raw-board-log', '--outline-ignored', '--total-combos=6+', '--max-moves=32')
            self.assertEqual(path_of(text), path_of(plan(name)), name)
            self.assertEqual(re.search(r'SOLVE ms=\d+ (.*?) weight', text)[1], re.search(r'SOLVE ms=\d+ (.*?) weight', plan(name))[1], name)

    def test_the_side_mark_of_the_wave_still_binds(self):
        """洛基 of battles 3 and 4 had the side mark of 6 combos: the plan of the tool meets it (the moves that were sent had 6)."""
        for name in ('b3w2', 'b4w2'):
            self.assertRegex(node(name, '--spin-frame', '--dry', '--raw-board-log', '--outline-ignored', '--total-combos=6+', '--max-moves=32'), r'combos=[6-9] ')


class Decision(unittest.TestCase):
    def test_the_greyed_plate_of_洛基_decides_on_the_icon_alone(self):
        for name in ('b3w2', 'b4w2'):
            d, why = decision(name)
            self.assertIsNotNone(d, why)
            self.assertEqual((d.via, d.team_id, sorted(v['id'] for v in d.variants)), ('icon', '1-28', ['loose', 'strict']))
            self.assertFalse(d.partial_ok)   # the loose variant has no partial case: the icon path covers only a complete outline

    @without_shape_grey_b
    def test_木法沙_needs_its_name_because_its_icon_reads_unknown(self):
        for name in ('b6w1', 'b7w1', 'b8w1', 'b9w1'):
            d, why = decision(name)
            self.assertIsNone(d)
            self.assertIn('not the greyed shape plate', why)
            d, why = decision(name, '木法沙')
            self.assertIsNotNone(d, why)
            self.assertEqual((d.via, [v['id'] for v in d.variants]), ('name', ['strict']))
            self.assertTrue(d.partial_ok)

    def test_the_log_line_names_the_decision_the_profile_and_the_evidence(self):
        d, _ = decision('b6w1', '木法沙')
        line = d.line('uncertain')
        self.assertTrue(line.startswith('OUTLINE_IGNORED by profile 1-28, evidence strict: 2026-12-15 arena battle 6 wave 1'), line)
        self.assertIn('[partial outline]', line)
        self.assertIn('outline seen: uncertain', line)

    def test_without_the_flag_or_the_team_the_strict_demand_stands(self):
        reading = defender.read(frame('b3w2'))
        self.assertIsNone(op.decide(PROFILE, False, reading, None)[0])
        self.assertIsNone(op.decide(None, True, reading, None)[0])
        self.assertIsNone(op.decide(team_profile.load(team_profile.path_of('1-29')), True, reading, None)[0])   # a team whose profile has no outline_play

    def test_a_variant_without_evidence_is_not_played(self):
        thin = copy.deepcopy(PROFILE)
        thin['outline_play']['variants'] = [v for v in thin['outline_play']['variants'] if v['id'] == 'loose']
        d, why = op.decide(thin, True, defender.read(frame('b6w1')), '木法沙', frame('b6w1'))
        self.assertIsNone(d)
        self.assertIn('no phone evidence for the variant strict', why)
        self.assertIsNotNone(op.decide(thin, True, defender.read(frame('b3w2')), '洛基', frame('b3w2'))[0])

    def test_an_ignore_that_is_not_proven_is_not_played(self):
        weak = copy.deepcopy(PROFILE)
        weak['ignores']['greyed_only'].append(weak['ignores']['proven'].pop(0))   # the shape ignore is only a sign now
        d, why = op.decide(weak, True, defender.read(frame('b3w2')), None)
        self.assertIsNone(d)
        self.assertIn('is not proven', why)

    @without_shape_grey_b
    def test_a_name_that_is_no_shape_rule_or_has_no_entry_is_not_played(self):
        reading = defender.read(frame('b6w1'))
        self.assertIn('not a shape rule', op.decide(PROFILE, True, reading, '黑嘉嘉', frame('b6w1'))[1])
        self.assertIn('not a shape rule', op.decide(PROFILE, True, reading, '米基利', frame('b6w1'))[1])
        self.assertIn('names no entry', op.decide(PROFILE, True, reading, '潔琪')[1])
        self.assertIsNone(op.decide(PROFILE, True, reading, 'unlisted')[0])   # `unlisted` says nothing about a shape

    def test_another_rule_on_the_icon_is_never_covered(self):
        for kind in ('sticky', 'shock', 'time_cut'):
            reading = defender.Reading(kind, '', (), 1.0, 0.1, 'x')
            self.assertIn(f'the icon reads {kind}', op.decide(PROFILE, True, reading, '木法沙')[1])
        for reading in (defender.Reading('none', '', (), 1.0, 0.0), defender.Reading('combo_floor', '6', ('--total-combos=6+',), 1.0, 0.1, 'x', floor=6)):
            self.assertIn('the icon reads', op.decide(PROFILE, True, reading, '木法沙')[1])
        marks = defender.Reading('puzzle', '', (), 1.0, 0.1, 'x', marks=('first_no:w@slot2',), ignored=('puzzle:proven',))
        self.assertIn('other marks', op.decide(PROFILE, True, marks, None)[1])
        self.assertIn('other marks', op.decide(PROFILE, True, marks, '洛基')[1])
        bright = defender.Reading('puzzle', '', (), 1.0, 0.1, 'x')   # a plate that is NOT greyed: the game does not say the team ignores it
        self.assertIn('not the greyed shape plate', op.decide(PROFILE, True, bright, None)[1])

    def test_a_partial_border_passes_only_for_a_variant_with_a_partial_case(self):
        loose, _ = op.decide(PROFILE, True, defender.read(frame('b3w2')), '洛基', frame('b3w2'))
        strict, _ = op.decide(PROFILE, True, defender.read(frame('b6w1')), '木法沙', frame('b6w1'))
        loose.check('complete')
        strict.check('complete')
        strict.check('uncertain')
        with self.assertRaisesRegex(op.Refusal, 'no partial case'):
            loose.check('uncertain')
        icon, _ = decision('b3w2')
        with self.assertRaisesRegex(op.Refusal, 'no partial case'):
            icon.check('uncertain')   # the icon cannot tell the variants apart: every variant must have the case

    def test_the_outline_seen_line_of_the_reader(self):
        self.assertEqual(op.outline_seen('x\n[TOS] OUTLINE_SEEN=complete cells=1,2\n'), 'complete')
        self.assertEqual(op.outline_seen('[TOS] OUTLINE_SEEN=uncertain: Puzzle outline is ambiguous'), 'uncertain')
        self.assertIsNone(op.outline_seen('[TOS] ABORT=puzzle_outline cells=1'))


class Profile(unittest.TestCase):
    def dump(self, change):
        data = copy.deepcopy(PROFILE)
        change(data)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '1-28.json'
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            return team_profile.load(path)

    def test_the_shipped_evidence_is_the_seven_sends(self):
        play = PROFILE['outline_play']
        self.assertEqual(play['ignore_key'], 'shape-shield')
        shipped = {v['id']: [c for c in v['evidence'] if c['date'] == '2026-12-15'] for v in play['variants']}   # the waves of 2026-12-14: test_wo119_outline.py
        ev = {k: [(c['where'].split(' (')[0], c['outline']) for c in cases] for k, cases in shipped.items()}
        self.assertEqual(ev['loose'], [('arena battle 3 wave 2', 'complete'), ('arena battle 4 wave 2', 'complete')])
        self.assertEqual([e[0] for e in ev['strict']], [f'arena battle {n} wave 1' for n in (6, 7, 8, 9, 10)])
        self.assertEqual([e[1] for e in ev['strict']], ['partial', 'complete', 'partial', 'partial', 'partial'])
        for cases in shipped.values():
            for c in cases:
                self.assertTrue(all(f.startswith('phone/screenshots/arena-1215/') for f in c['frames']), c)

    def test_the_ignore_key_must_be_proven(self):
        with self.assertRaisesRegex(ValueError, 'not in ignores.proven'):
            self.dump(lambda d: d['outline_play'].update(ignore_key='start-end'))

    def test_the_evidence_must_name_the_battle_and_the_wave(self):
        def change(d):
            d['outline_play']['variants'][0]['evidence'][0]['where'] = 'it worked'
        with self.assertRaisesRegex(ValueError, 'name the battle and the wave'):
            self.dump(change)

    def test_a_variant_twice_is_refused(self):
        def change(d):
            d['outline_play']['variants'].append(copy.deepcopy(d['outline_play']['variants'][0]))
        with self.assertRaisesRegex(ValueError, 'a variant twice'):
            self.dump(change)


class SeventhSend(unittest.TestCase):
    """Battle 10 wave 1 (the last of the evening five): the decision is granted, but one cell is a badge of unsure colour. Before work order 96 the tool refused the board (the commander typed the cell by eye); now the symbol decides the cell."""

    def test_the_reader_names_the_unsure_cell_and_stops(self):
        text = node('b10w1', '--turn-frame', '--dry', '--inspect-cells', '--outline-ignored')
        self.assertIn('OUTLINE_SEEN=uncertain', text)
        self.assertIn('ABORT=unknown-or-special 3,2:Badge?Heart/Light', text)
        self.assertNotIn('ORDINARY_CELLS', text)

    def test_the_decision_is_granted_and_the_symbol_decides_the_unsure_cell(self):
        """Work order 96 (item 3): this cell (3,2, `Badge?Heart/Light`: the commander typed it by eye) was refused here. The symbol in the middle of the rune is a heart (similarity 1.00, margin 0.77),
        one of the two candidates, so the gate now passes it as Heart with a note. The plan of this fixture has no typed board (a `BOARD - DETECTED` table), so the picture decides; a plan with
        a typed board must agree (test_wo96_symbols)."""
        d, why = decision('b10w1', '木法沙')
        self.assertIsNotNone(d, why)
        with tempfile.TemporaryDirectory() as empty, tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ref.png'
            cv2.imwrite(str(path), frame('b10w1'))
            with special_cells.outline_scope(d):
                pre = special_cells.PreTouch(path, route=path_of(plan('b10w1')), plan_text=plan('b10w1'), review=Path(empty))
                pre.preflight()
            self.assertTrue(any('3,2' in n and 'symbol in the middle of the rune is Heart' in n for n in pre.notes), pre.notes)

    def test_a_symbol_that_is_not_one_of_the_candidates_keeps_the_refusal(self):
        d, _ = decision('b10w1', '木法沙')
        with tempfile.TemporaryDirectory() as empty, tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ref.png'
            frame_ = frame('b10w1').copy()
            frame_[620 + 2 * 90 + 15:620 + 2 * 90 + 75, 3 * 90 + 15:3 * 90 + 75] = 40   # no symbol on the cell
            cv2.imwrite(str(path), frame_)
            with special_cells.outline_scope(d):
                with self.assertRaises(special_cells.Refused):
                    special_cells.PreTouch(path, route=path_of(plan('b10w1')), plan_text=plan('b10w1'), review=Path(empty)).preflight()

    def test_the_planner_refuses_it_too(self):
        d, _ = decision('b10w1', '木法沙')
        with tempfile.TemporaryDirectory() as tmp, special_cells.outline_scope(d):
            with self.assertRaisesRegex(turn.Stop, 'unknown-or-special 3,2'):
                turn.dry(frame('b10w1'), ['--total-combos=6+', '--max-moves=32'], 60, Path(tmp) / 'plan.log')


class Gate(unittest.TestCase):
    """The gate before the touch (special_cells.PreTouch) reads the cells of an outline board only inside the scope of a decision, and judges every cell as on any board."""

    def pre(self, name, image=None, scoped=True, review=None, text=None):
        image = frame(name) if image is None else image
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ref.png'
            cv2.imwrite(str(path), image)
            d, _ = decision(name, '木法沙' if name[1] in '6789' else None)
            text = plan(name) if text is None else text
            with special_cells.outline_scope(d if scoped else None):
                pre = special_cells.PreTouch(path, route=path_of(plan(name)), plan_text=text, review=Path(review) if review else None)
                pre.preflight()
                pre.veto(image)
            return pre

    def test_every_recorded_outline_board_passes_with_thirty_accepted_badge_cells(self):
        for name in NAMES:
            pre = self.pre(name)
            self.assertTrue(any('eye badge (race_badge) at 30 cell(s)' in n for n in pre.notes), (name, pre.notes))

    def test_the_scope_ends_with_the_block(self):
        self.pre('b3w2')
        self.assertIsNone(special_cells.OUTLINE_IGNORED)

    def test_a_plan_with_another_colour_under_a_badge_is_refused(self):
        text = plan('b3w2').replace('BOARD_ROW0=', 'BOARD_ROW0=')
        wrong = re.sub(r'(\[TOS\] BOARD_ROW0=)Dark', r'\1Light', text) if 'BOARD_ROW0=Dark' in text else text
        # the plan log of a hand send has the board as a table; the tool's own log has BOARD_ROW lines: build them from the typed board
        rows = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(board_of('b3w2')[6 * y:6 * y + 6]) for y in range(5))
        bad = board_of('b3w2')
        bad[0] = 'Light'
        bad_rows = '\n'.join(f'[TOS] BOARD_ROW{y}=' + ','.join(bad[6 * y:6 * y + 6]) for y in range(5))
        self.pre('b3w2', text=rows)   # the right letters pass
        with self.assertRaisesRegex(special_cells.Refused, 'plan has l at \\(0, 0\\)'):
            self.pre('b3w2', text=bad_rows)

    def test_an_outline_with_a_shocked_rune_is_refused(self):
        shocked = cv2.imread(str(FX / 'shocked-cell.png'))
        top = drag.BOARD_TOP // 2
        for name, (x, y) in (('b3w2', (1, 1)), ('b7w1', (4, 4))):
            image = frame(name).copy()
            image[top + 90 * y:top + 90 * (y + 1), 90 * x:90 * (x + 1)] = shocked
            with tempfile.TemporaryDirectory() as empty:
                text = node(image, '--turn-frame', '--dry', '--inspect-cells', '--outline-ignored')
                self.assertRegex(text, rf'ABORT=unknown-or-special {x},{y}:', name)   # the reader itself stops
                with self.assertRaisesRegex(special_cells.Refused, rf'Unknown or special rune without a user answer: {x},{y}:'):
                    self.pre(name, image, review=empty)

    def test_a_cell_that_cannot_be_read_is_refused(self):
        top = drag.BOARD_TOP // 2
        rng = np.random.default_rng(1)
        for kind, patch in (('noise', rng.integers(0, 255, (90, 90, 3), dtype=np.uint8)), ('dark block', np.full((90, 90, 3), 40, np.uint8))):
            image = frame('b6w1').copy()
            image[top + 90 * 2:top + 90 * 3, 90 * 3:90 * 4] = patch
            with tempfile.TemporaryDirectory() as empty:
                with self.assertRaisesRegex(special_cells.Refused, r'Unknown or special rune without a user answer: 3,2:', msg=kind):
                    self.pre('b6w1', image, review=empty)

    def test_without_a_decision_the_outline_board_is_not_read(self):
        text = node('b3w2', '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb')
        self.assertIn('ABORT=puzzle_outline', text)
        self.assertNotIn('BADGE_CELLS', text)


class Tools(unittest.TestCase):
    def options(self, name, defender_name=None, team=PROFILE, use=True):
        a = SimpleNamespace(wave=2, team=team, use_team_ignores=use, defender_pending=defender_name, flags=[], move_time=None, time_cut_ms=None, wave_move_time=None,
                            stage=dict(waves=[1, 2, 3, 4, 5]), wave_outline={})
        return a

    def flags(self, a, name):
        record = {}
        return turn.defender_flags(a, frame(name), record, {}, None), record

    def test_turn_lifts_the_shape_stop_for_the_greyed_plate_and_keeps_the_side_mark_flag(self):
        for name in ('b3w2', 'b4w2'):
            a = self.options(name)
            flags, record = self.flags(a, name)
            self.assertIn('--total-combos=6+', flags, name)
            self.assertIsNotNone(a.wave_outline[2], name)
            self.assertEqual(record['outline_play'], 'icon')

    def test_turn_without_the_flag_or_the_team_stops_as_before(self):
        for kwargs in (dict(use=False), dict(team=None, use=False)):
            a = self.options('b3w2', **kwargs)
            with self.assertRaisesRegex(turn.Stop, 'plan_handoff:defender_skill:puzzle'):
                self.flags(a, 'b3w2')
            self.assertIsNone(a.wave_outline[2])

    @without_shape_grey_b
    def test_turn_木法沙_needs_the_name_unknown_icon_stops_without_it(self):
        a = self.options('b6w1')
        with self.assertRaisesRegex(turn.Stop, 'plan_handoff:defender_skill:unknown'):
            self.flags(a, 'b6w1')
        a = self.options('b6w1', '木法沙')
        flags, record = self.flags(a, 'b6w1')
        self.assertEqual(record['outline_play'], 'name')
        self.assertIsNone(a.defender_pending)   # the name was used for this wave only

    @without_shape_grey_b
    def test_turn_another_unknown_defender_is_still_a_stop_with_the_decision_of_a_non_shape_name(self):
        a = self.options('b6w1', '米基利')
        with self.assertRaisesRegex(turn.Stop, 'plan_handoff:defender_skill:unknown'):
            self.flags(a, 'b6w1')

    def test_turn_dry_plans_the_outline_board_inside_the_scope_and_refuses_it_outside(self):
        d, _ = decision('b7w1', '木法沙')
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'plan.log'
            with special_cells.outline_scope(d):
                path, labels = turn.dry(frame('b7w1'), ['--total-combos=6+', '--max-moves=32'], 60, log)
            self.assertEqual(path, path_of(plan('b7w1')))
            self.assertEqual(labels, board_of('b7w1'))
            self.assertEqual(op.outline_seen(log.read_text(encoding='utf-8-sig')), 'complete')
            with self.assertRaisesRegex(turn.Stop, 'puzzle_outline'):
                turn.dry(frame('b7w1'), ['--total-combos=6+', '--max-moves=32'], 60, Path(tmp) / 'plan2.log')

    def test_turn_inspect_cells_reads_the_board_under_the_border_and_the_gallery_accepts_it(self):
        d, _ = decision('b3w2')
        with special_cells.outline_scope(d):
            labels = turn.inspect_cells(frame('b3w2'), turn.atlas(), 60)
        self.assertEqual(list(labels), board_of('b3w2'))

    @without_shape_grey_b
    def test_spin_one_decides_from_the_frame_and_needs_a_team(self):
        arena = lambda **kw: dict(dict(defender=None, arena=True, use_ignores=True), **kw)   # noqa: E731
        self.assertIsNotNone(spin_one.outline_decision(PROFILE, arena(), frame('b3w2')))
        self.assertIsNone(spin_one.outline_decision(PROFILE, arena(), frame('b6w1')))   # unknown icon, no name
        self.assertIsNotNone(spin_one.outline_decision(PROFILE, arena(defender='木法沙'), frame('b6w1')))
        self.assertIsNone(spin_one.outline_decision(PROFILE, arena(use_ignores=False), frame('b3w2')))
        with self.assertRaisesRegex(ValueError, 'needs a team profile'):
            spin_one.outline_decision(None, arena(), frame('b3w2'))


if __name__ == '__main__':
    unittest.main()
